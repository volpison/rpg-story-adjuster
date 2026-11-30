import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.strings import script_refs, text_refs  # noqa: E402


def numbers(refs):
    return [(r.kind, r.how, r.number) for r in refs]


class ScriptTests(unittest.TestCase):
    def test_value_set_value_and_data(self):
        refs = script_refs("$gameSwitches.value(10) && $gameVariables.setValue( 4 , 5); $gameVariables._data[7]")
        self.assertEqual(numbers(refs), [("switch", "read", 10), ("variable", "set", 4), ("variable", "uses", 7)])

    def test_the_offsets_point_at_the_number(self):
        text = "x = $gameSwitches.value( 10 )"
        r = script_refs(text)[0]
        self.assertEqual(text[r.start:r.end], "10")

    def test_self_switches_are_not_switches(self):
        self.assertEqual(script_refs("$gameSelfSwitches.setValue(key, true)"), [])

    def test_a_non_number_is_dynamic(self):
        for arg in ("x", "x+1", "10 + 1", "a[2]", "0x10", "1.5"):
            self.assertIsNone(script_refs(f"$gameVariables.value({arg})")[0].number, arg)

    def test_a_nested_call_is_one_dynamic_reference(self):
        refs = script_refs("$gameVariables.value($gameVariables.value(3))")
        self.assertEqual([r.number for r in refs], [None, 3])

    def test_comment_and_string_contexts(self):
        text = "// $gameSwitches.value(3)\n/* $gameSwitches.value(4) */\ns = '$gameSwitches.value(5)'\n$gameSwitches.value(6)"
        self.assertEqual([r.context for r in script_refs(text)], ["comment", "comment", "string", "code"])

    def test_template_text_is_a_string_but_its_substitution_is_code(self):
        refs = script_refs("s = `$gameVariables.value(1) ${$gameVariables.value(4)} {$gameVariables.value(5)}`")
        self.assertEqual([(r.number, r.context) for r in refs], [(1, "string"), (4, "code"), (5, "string")])

    def test_code_after_a_template_with_nested_braces_is_code(self):
        refs = script_refs("s = `${ {a: 1}.a } x`; $gameSwitches.value(2)")
        self.assertEqual([(r.number, r.context) for r in refs], [(2, "code")])

    def test_a_huge_number_is_dynamic_not_a_crash(self):
        huge = "9" * 5000
        self.assertIsNone(script_refs(f"$gameSwitches.value({huge})")[0].number)
        self.assertEqual([r.number for r in text_refs(f"\\V[{huge}]")], [None])

    def test_a_call_cut_off_by_the_end_is_dynamic_and_does_not_crash(self):
        self.assertIsNone(script_refs("$gameSwitches.value(10")[0].number)

    def test_other_text_and_non_strings(self):
        self.assertEqual(script_refs("var a = 1;"), [])
        self.assertEqual(script_refs(None), [])
        self.assertEqual(script_refs(5), [])


class TextCodeTests(unittest.TestCase):
    def test_v_in_either_case(self):
        self.assertEqual([r.number for r in text_refs("\\V[10] and \\v[3]")], [10, 3])

    def test_an_escaped_backslash_is_not_a_code(self):
        self.assertEqual(text_refs("\\\\V[10]"), [])
        self.assertEqual([r.number for r in text_refs("\\\\\\V[2]")], [2])

    def test_nested_code_is_dynamic_outside_and_plain_inside(self):
        self.assertEqual([r.number for r in text_refs("\\V[\\V[3]]")], [None, 3])

    def test_other_codes_are_not_variables(self):
        self.assertEqual(text_refs("\\n[2] \\c[6] \\S[4] \\{"), [])

    def test_no_backslash_no_refs(self):
        self.assertEqual(text_refs("hello"), [])
        self.assertEqual(text_refs(None), [])


if __name__ == "__main__":
    unittest.main()
