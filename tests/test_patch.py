import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.patch import MAX_INT, IntPatch, PatchError, _check_only_patched_changed, patch_ints  # noqa: E402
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
        with mock.patch("rpg_story_adjuster.patch._check_only_patched_changed",
                        side_effect=PatchError("proof failed")) as proof:
            with self.assertRaisesRegex(PatchError, "proof failed"):
                patch_ints(MAP_LAYOUT, [IntPatch(BRANCH_VAR, 4, 9)])
        proof.assert_called_once()

    def test_catches_a_list_length_change(self):
        with self.assertRaisesRegex(PatchError, "length"):
            self.check([1, 2], [1, 2, 3])


if __name__ == "__main__":
    unittest.main()
