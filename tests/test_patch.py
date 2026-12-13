import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.patch import (MAX_INT, IntPatch, ListPatch, PatchError,  # noqa: E402
                                       _check_only_patched_changed, patch_ints, patch_lists)
from rpg_story_adjuster.span import BOM  # noqa: E402
from tests.fixtures import BRANCH_VAR, LIST, MAP_LAYOUT, SET_TARGET, SWITCH_RANGE  # noqa: E402


class PatchTests(unittest.TestCase):
    def test_changes_only_the_number(self):
        out = patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, 47)])
        self.assertEqual(out, MAP_LAYOUT.replace(b"[1,4,0,10,1]", b"[1,47,0,10,1]"))

    def test_the_length_may_change(self):
        out = patch_ints(MAP_LAYOUT, [IntPatch(SWITCH_RANGE, 24, 5)])
        self.assertEqual(len(out), len(MAP_LAYOUT) - 1)
        self.assertIn(b'"parameters":[5,24,0]', out)

    def test_several_patches_in_one_file_even_in_one_command(self):
        out = patch_ints(MAP_LAYOUT, [IntPatch(SET_TARGET, 4, 100), IntPatch(SET_TARGET[:-1] + (1,), 4, 2000),
                                      IntPatch(BRANCH_VAR, 4, 7)])
        self.assertIn(b'"parameters":[100,2000,0,3,0,17,0]', out)
        self.assertIn(b'"parameters":[1,7,0,10,1]', out)

    def test_patch_order_does_not_matter(self):
        a = IntPatch(BRANCH_VAR, 4, 123456)
        b = IntPatch(SWITCH_RANGE, 24, 9)
        self.assertEqual(patch_ints(MAP_LAYOUT, [a, b]), patch_ints(MAP_LAYOUT, [b, a]))

    def test_no_patches_returns_the_same_bytes(self):
        self.assertIs(patch_ints(MAP_LAYOUT, []), MAP_LAYOUT)

    def test_a_patch_to_the_same_value_changes_nothing(self):
        self.assertEqual(patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, 4)]), MAP_LAYOUT)

    def test_a_patch_to_the_same_value_keeps_the_bytes_even_when_written_differently(self):
        raw = b'{"a":-0,"b":5}'
        self.assertIs(patch_ints(raw, [IntPatch(("a",), 0, 0)]), raw)
        self.assertEqual(patch_ints(raw, [IntPatch(("a",), 0, 0), IntPatch(("b",), 5, 6)]), b'{"a":-0,"b":6}')

    def test_a_same_value_patch_is_still_checked(self):
        with self.assertRaisesRegex(PatchError, "Scan again"):
            patch_ints(b'{"a":-0}', [IntPatch(("a",), 1, 1)])

    def test_negative_and_zero_values(self):
        self.assertIn(b"[1,-3,0,10,1]", patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, -3)]))
        self.assertIn(b"[1,0,0,10,1]", patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, 0)]))

    def test_windows_line_endings_and_byte_order_mark_survive(self):
        raw = BOM + MAP_LAYOUT.replace(b"\n", b"\r\n")
        out = patch_ints(raw, [IntPatch(BRANCH_VAR, 4, 9)])
        self.assertEqual(out, raw.replace(b"[1,4,0,10,1]", b"[1,9,0,10,1]"))

    def test_text_with_escapes_and_accents_is_byte_identical(self):
        out = patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, 9)])
        self.assertIn(b'["Line \\"one\\" \xc3\xa9"]', out)

    def test_a_number_before_a_float_or_exponent_is_left_alone(self):
        raw = b'{"a":[1,2.0,3e2,4]}'
        self.assertEqual(patch_ints(raw, [IntPatch(("a", 3), 4, 40)]), b'{"a":[1,2.0,3e2,40]}')


class RefusalTests(unittest.TestCase):
    def refused(self, patches, raw=MAP_LAYOUT, pattern=""):
        with self.assertRaisesRegex(PatchError, pattern):
            patch_ints(raw, patches)

    def test_the_file_changed_since_the_scan(self):
        self.refused([IntPatch(BRANCH_VAR, 5, 47)], pattern="is 4, not 5.*Scan again")

    def test_a_missing_path(self):
        self.refused([IntPatch(LIST + (99, "parameters", 0), 1, 2)], pattern="does not exist")
        self.refused([IntPatch(("nope",), 1, 2)], pattern="does not exist")

    def test_containers_are_not_numbers(self):
        self.refused([IntPatch(LIST + (0, "parameters"), 1, 2)], pattern="does not exist")

    def test_a_string_that_looks_like_a_number_is_not_patched(self):
        raw = b'{"a":"123"}'
        self.refused([IntPatch(("a",), 123, 4)], raw=raw, pattern="not a whole number.*string")

    def test_floats_booleans_and_null_are_not_patched(self):
        raw = b'{"f":2.5,"e":1e2,"b":true,"n":null}'
        for key in "febn":
            with self.subTest(key=key):
                self.refused([IntPatch((key,), 1, 2)], raw=raw, pattern="not a whole number")

    def test_two_patches_for_one_path(self):
        self.refused([IntPatch(BRANCH_VAR, 4, 5), IntPatch(BRANCH_VAR, 4, 6)], pattern="twice")

    def test_values_that_are_not_whole_numbers(self):
        for bad in (True, 2.0, "7", None):
            with self.subTest(new=bad):
                self.refused([IntPatch(BRANCH_VAR, 4, bad)], pattern="not a whole number")
        self.refused([IntPatch(BRANCH_VAR, True, 5)], pattern="not a whole number")

    def test_numbers_beyond_what_the_game_reads_exactly(self):
        patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, MAX_INT)])
        self.refused([IntPatch(BRANCH_VAR, 4, MAX_INT + 1)], pattern="too large")
        self.refused([IntPatch(BRANCH_VAR, 4, -MAX_INT - 1)], pattern="too large")

    def test_a_file_that_is_not_json_is_not_touched(self):
        self.refused([IntPatch(("a",), 1, 2)], raw=b'{"a":1,', pattern="cannot be read as JSON")
        self.refused([IntPatch(("a",), 1, 2)], raw=b'{"a":1,"a":1}', pattern="appears twice")

    def test_one_bad_patch_stops_them_all(self):
        with self.assertRaises(PatchError):
            patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, 9), IntPatch(SWITCH_RANGE, 99, 1)])


class ProofTests(unittest.TestCase):
    """The proof must catch a wrong edit on its own: it is the part that does not trust the edit."""

    def check(self, before, after, new_values=None):
        _check_only_patched_changed(before, after, (), new_values or {})

    def test_accepts_the_patched_value_and_nothing_else(self):
        self.check({"a": [1, 2]}, {"a": [1, 9]}, {("a", 1): 9})

    def test_catches_an_unlisted_value_changing(self):
        with self.assertRaisesRegex(PatchError, "alter"):
            self.check({"a": [1, 2]}, {"a": [1, 3]}, {("a", 0): 1})

    def test_catches_a_patched_value_that_is_not_the_new_one(self):
        with self.assertRaisesRegex(PatchError, "not 9"):
            self.check({"a": 1}, {"a": 8}, {("a",): 9})

    def test_catches_a_kind_change(self):
        for after in (1.0, True, "1", None, [1]):
            with self.subTest(after=after):
                with self.assertRaises(PatchError):
                    self.check({"a": 1, "b": 0}, {"a": after, "b": 0}, {("b",): 0})

    def test_catches_keys_added_removed_or_reordered(self):
        for after in ({"a": 1}, {"a": 1, "b": 2, "c": 3}, {"b": 2, "a": 1}):
            with self.subTest(after=after):
                with self.assertRaisesRegex(PatchError, "keys"):
                    self.check({"a": 1, "b": 2}, after)

    def test_patch_ints_runs_the_proof_before_returning_bytes(self):
        with lying_second_reading(lambda value: value.__setitem__("autoplayBgm", False)):
            with self.assertRaisesRegex(PatchError, "would alter"):
                patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, 9)])

    def test_a_change_that_only_the_slow_walk_can_explain_is_still_refused(self):
        with lying_second_reading(lambda value: value["events"][1].__setitem__("x", 1.0)):   # 1 became 1.0
            with self.assertRaises(PatchError):
                patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, 9)])

    def test_catches_a_list_length_change(self):
        with self.assertRaisesRegex(PatchError, "length"):
            self.check([1, 2], [1, 2, 3])


def lying_second_reading(corrupt):
    """Patch the reader so that the second reading of a file (the proof's) sees a value changed by `corrupt`."""
    from rpg_story_adjuster import fastjson
    real = fastjson.load
    calls = []

    def fake(raw):
        calls.append(1)
        value, text, base = real(raw)
        if len(calls) == 2:
            corrupt(value)
        return value, text, base
    return mock.patch("rpg_story_adjuster.patch.fastjson.load", side_effect=fake)


class ListPatchTests(unittest.TestCase):
    OLD = [{"code": 111, "indent": 0, "parameters": [1, 4, 0, 10, 1]},
           {"code": 122, "indent": 1, "parameters": [4, 4, 0, 3, 0, 17, 0]},
           {"code": 401, "indent": 1, "parameters": ["Line \"one\" \u00e9"]},
           {"code": 121, "indent": 1, "parameters": [24, 24, 0]},
           {"code": 0, "indent": 0, "parameters": []}]

    def test_the_old_list_is_what_the_file_has(self):
        import json
        self.assertEqual(json.loads(MAP_LAYOUT.decode("utf-8"))["events"][1]["pages"][0]["list"], self.OLD)

    def test_a_patch_that_changes_nothing_leaves_the_bytes_identical(self):
        self.assertEqual(patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, list(self.OLD))]), MAP_LAYOUT)
        self.assertEqual(patch_lists(MAP_LAYOUT, []), MAP_LAYOUT)

    def test_a_list_with_fewer_and_with_more_commands(self):
        shorter = [self.OLD[0], self.OLD[4]]
        out = patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, shorter)])
        self.assertIn(b'"list":[{"code":111,"indent":0,"parameters":[1,4,0,10,1]},{"code":0,"indent":0,"parameters":[]}]', out)
        longer = self.OLD[:4] + [{"code": 123, "indent": 1, "parameters": ["A", 0]}] + self.OLD[4:]
        out = patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, longer)])
        self.assertIn(b'{"code":123,"indent":1,"parameters":["A",0]}', out)

    def test_everything_outside_the_list_is_byte_identical(self):
        new = [dict(self.OLD[0]), self.OLD[4]]
        out = patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, new)])
        head = MAP_LAYOUT[:MAP_LAYOUT.index(b'"list":[') + len(b'"list":')]
        tail = MAP_LAYOUT[MAP_LAYOUT.index(b'}],"x":4,"y":7}'):]
        self.assertTrue(out.startswith(head))
        self.assertTrue(out.endswith(tail))

    def test_text_comes_out_as_utf8_not_escaped(self):
        new = self.OLD[:2] + [{"code": 401, "indent": 1, "parameters": ["Caf\u00e9 \u2603 \"x\" \\n"]}] + self.OLD[4:]
        out = patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, new)])
        self.assertIn('"Caf\u00e9 \u2603 \\"x\\" \\\\n"'.encode("utf-8"), out)

    def test_refused_when_the_file_is_not_the_one_that_was_read(self):
        stale = [dict(self.OLD[0], indent=1)] + self.OLD[1:]
        with self.assertRaisesRegex(PatchError, "file changed"):
            patch_lists(MAP_LAYOUT, [ListPatch(LIST, stale, [])])
        flipped = [dict(c) for c in self.OLD]
        flipped[3] = {"code": 121, "indent": 1, "parameters": [24, 24, False]}     # 0 is not false
        with self.assertRaisesRegex(PatchError, "file changed"):
            patch_lists(MAP_LAYOUT, [ListPatch(LIST, flipped, [])])

    def test_refused_when_the_path_is_not_a_list(self):
        for path in (LIST + (0,), LIST + (0, "code"), ("events", 9, "pages"), ("nothing",)):
            with self.subTest(path=path):
                with self.assertRaisesRegex(PatchError, "not a list in the file"):
                    patch_lists(MAP_LAYOUT, [ListPatch(path, self.OLD, [])])

    def test_refused_when_a_value_is_not_a_list(self):
        with self.assertRaisesRegex(PatchError, "not a list"):
            patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, "x")])
        with self.assertRaisesRegex(PatchError, "not a list"):
            patch_lists(MAP_LAYOUT, [ListPatch(LIST, None, [])])

    def test_refused_when_the_new_list_cannot_be_written(self):
        for bad in ([{"code": float("nan")}], [{"code": object()}], [{"code": "\ud800"}]):
            with self.subTest(bad=bad):
                with self.assertRaisesRegex(PatchError, "cannot be written"):
                    patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, bad)])

    def test_a_new_list_nested_beyond_the_limit_is_a_refusal_not_a_crash(self):
        for depth in (100, 5000, 300000):                   # past the reader's limit, then past Python's recursion limit
            deep = []
            for _ in range(depth):
                deep = [deep]
            for old, raw in (([], b'{"list":[]}'), (self.OLD, MAP_LAYOUT)):
                with self.subTest(depth=depth, old=len(old)):
                    path = ("list",) if raw is not MAP_LAYOUT else LIST
                    with self.assertRaisesRegex(PatchError, "nested too deeply|nesting deeper"):
                        patch_lists(raw, [ListPatch(path, old, deep)])
        shallow = []
        for _ in range(10):
            shallow = [shallow]
        out = patch_lists(b'{"list":[]}', [ListPatch(("list",), [], shallow)])     # an ordinary list still works
        self.assertEqual(out, b'{"list":[[[[[[[[[[[]]]]]]]]]]]}')

    def test_two_patches_on_the_same_place_or_one_inside_the_other_are_refused(self):
        with self.assertRaisesRegex(PatchError, "one holds the other"):
            patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, []), ListPatch(LIST, self.OLD, [])])
        with self.assertRaisesRegex(PatchError, "one holds the other"):
            patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, []), ListPatch(("events", 1, "pages"), [], [])])

    def test_two_lists_in_one_file(self):
        raw = b'{"a":{"list":[1, 2]},"b":{"list":[3]},"n":1.50}'
        out = patch_lists(raw, [ListPatch(("a", "list"), [1, 2], [9]), ListPatch(("b", "list"), [3], [4, 5])])
        self.assertEqual(out, b'{"a":{"list":[9]},"b":{"list":[4,5]},"n":1.50}')

    def test_the_file_must_be_json_and_a_bom_is_kept(self):
        with self.assertRaisesRegex(PatchError, "cannot be read as JSON"):
            patch_lists(b"{not json", [ListPatch(("a",), [], [])])
        raw = BOM + b'{"list":[1]}'
        self.assertEqual(patch_lists(raw, [ListPatch(("list",), [1], [2])]), BOM + b'{"list":[2]}')

    def test_the_proof_catches_a_change_outside_the_list(self):
        with lying_second_reading(lambda value: value.__setitem__("autoplayBgm", False)):    # what it "sees" after
            with self.assertRaisesRegex(PatchError, "would alter"):
                patch_lists(MAP_LAYOUT, [ListPatch(LIST, self.OLD, [self.OLD[4]])])


if __name__ == "__main__":
    unittest.main()
