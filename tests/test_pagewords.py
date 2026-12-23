"""The one line about when a page starts (`pagewords.py`), and its use in `print`."""
import copy
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import printer  # noqa: E402
from rpg_story_adjuster.pagewords import describe_common, describe_page  # noqa: E402
from rpg_story_adjuster.parser import parse_text  # noqa: E402
from tests import corpus  # noqa: E402
from tests.test_print_command import run  # noqa: E402

NONE = {"switch1Valid": False, "switch2Valid": False, "variableValid": False, "selfSwitchValid": False,
        "itemValid": False, "actorValid": False, "switch1Id": 1, "switch2Id": 1, "variableId": 1,
        "variableValue": 0, "selfSwitchCh": "A", "itemId": 1, "actorId": 1}


UNSHOWN = "a condition this tool cannot show"
AUTORUN_UNSHOWN = f"starts: autorun; needs: {UNSHOWN}"


class DescribePageTests(unittest.TestCase):
    def page(self, trigger=0, **conditions):
        return {"trigger": trigger, "conditions": {**NONE, **conditions}}

    def test_every_trigger_has_its_word(self):
        words = [describe_page(self.page(t)) for t in range(5)]
        self.assertEqual(words, [f"starts: {w}; no condition" for w in
                                 ("action button", "player touch", "event touch", "autorun", "parallel")])

    def test_every_kind_of_condition_is_said(self):
        page = self.page(3, switch1Valid=True, switch1Id=5, switch2Valid=True, switch2Id=6, variableValid=True,
                         variableId=7, variableValue=2, selfSwitchValid=True, selfSwitchCh="C",
                         itemValid=True, itemId=8, actorValid=True, actorId=9)
        self.assertEqual(describe_page(page), "starts: autorun; needs: switch 5 is on and switch 6 is on and "
                         "variable 7 is at least 2 and self switch C is on and the party has item 8 and "
                         "actor 9 is in the party")

    def test_a_condition_that_is_not_ticked_is_not_said(self):
        self.assertEqual(describe_page(self.page(3, switch1Id=99)), "starts: autorun; no condition")

    def test_odd_values_never_crash_and_are_never_called_no_condition(self):
        for odd in (None, [], "x", {"trigger": "3"}, {"trigger": True}, {"trigger": 9}):
            self.assertIsNone(describe_page(odd))
        page = self.page(3, switch1Valid=True, switch1Id="5", variableValid=True, variableId=1, variableValue=None,
                         selfSwitchValid=True, selfSwitchCh=3)
        self.assertEqual(describe_page(page), AUTORUN_UNSHOWN)
        self.assertEqual(describe_page({"trigger": 3, "conditions": 5}), AUTORUN_UNSHOWN)
        self.assertEqual(describe_page({"trigger": 3}), AUTORUN_UNSHOWN)
        mixed = self.page(3, switch1Valid=True, switch1Id=5, actorValid=True, actorId="x")
        self.assertEqual(describe_page(mixed), f"starts: autorun; needs: switch 5 is on and {UNSHOWN}")

    def test_a_condition_flag_that_is_not_a_boolean_is_a_condition_not_shown(self):
        for flag in ("switch1Valid", "switch2Valid", "variableValid", "selfSwitchValid", "itemValid", "actorValid"):
            for odd in (1, "true", 0, []):
                page = self.page(3, **{flag: odd})
                self.assertEqual(describe_page(page), AUTORUN_UNSHOWN, f"{flag}={odd!r}")
        page = {"trigger": 3, "conditions": {"switch1Valid": True, "switch1Id": 4}}   # the other flags are missing
        self.assertEqual(describe_page(page), "starts: autorun; needs: switch 4 is on")

    def test_a_self_switch_letter_that_is_not_one_printable_character_is_a_condition_not_shown(self):
        for letter in ("A\nunexpected", "AB", "\n", "\u2028", ""):
            page = self.page(3, selfSwitchValid=True, selfSwitchCh=letter)
            self.assertEqual(describe_page(page), AUTORUN_UNSHOWN, repr(letter))
        self.assertEqual(describe_page(self.page(3, selfSwitchValid=True, selfSwitchCh="D")),
                         "starts: autorun; needs: self switch D is on")

    def test_common_events(self):
        self.assertEqual(describe_common({"trigger": 0, "switchId": 4}),
                         "starts: when called by an event, item or skill")
        self.assertEqual(describe_common({"trigger": 1, "switchId": 4}), "starts: autorun while switch 4 is on")
        self.assertEqual(describe_common({"trigger": 2, "switchId": 0}), "starts: parallel, but no switch is chosen")
        self.assertEqual(describe_common({"trigger": 1}), "starts: autorun, but no switch is chosen")
        self.assertIsNone(describe_common({"trigger": 3}))
        self.assertIsNone(describe_common({"trigger": -1}))
        self.assertIsNone(describe_common({"trigger": "1"}))
        self.assertIsNone(describe_common(None))


class PrintTests(unittest.TestCase):
    def data(self):
        value = copy.deepcopy(corpus.project_data()["Map001.json"])
        for event in value["events"]:
            if event:
                for page in event["pages"]:
                    page["trigger"] = 3
                    page["conditions"] = {**NONE, "switch1Valid": True, "switch1Id": 1823}
        return value

    def test_the_line_is_under_each_page_and_only_when_asked(self):
        value = self.data()
        plain = printer.print_file("Map001.json", value)
        described = printer.print_file("Map001.json", value, describe=True)
        self.assertNotIn("# starts", plain)
        self.assertIn("  page 1\n    # starts: autorun; needs: switch 1823 is on\n", described)

    def test_the_text_parser_reads_it_as_the_same_text(self):
        value = self.data()
        def meaning(text):                 # everything but the line numbers, which the extra lines move
            parsed = parse_text(text)
            return parsed.name, parsed.base, [(c.owner, c.owner_id, c.page, c.records) for c in parsed.lists]

        self.assertEqual(meaning(printer.print_file("Map001.json", value, describe=True)),
                         meaning(printer.print_file("Map001.json", value)))

    def test_a_strange_self_switch_letter_does_not_break_reading_the_text_back(self):
        value = self.data()
        for event in value["events"]:
            if event:
                event["pages"][0]["conditions"].update(selfSwitchValid=True, selfSwitchCh="A\nunexpected")
        text = printer.print_file("Map001.json", value, describe=True)
        self.assertNotIn("unexpected", text)
        parse_text(text)                      # must not raise

    def test_common_events_say_how_they_start(self):
        text = printer.print_file("CommonEvents.json", corpus.project_data()["CommonEvents.json"], describe=True)
        self.assertIn('common event 1 "Greeting"\n  # starts: when called by an event, item or skill\n', text)

    def test_the_console_print_has_it_and_the_files_written_to_a_folder_do_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = corpus.write_corpus(Path(tmp) / "game" / "data")
            code, out, _ = run("print", str(data), "--file", "CommonEvents.json")
            self.assertEqual(code, 0)
            self.assertIn("  # starts: ", out)
            code, _, _ = run("print", str(data), "--out", str(Path(tmp) / "text"))
            self.assertEqual(code, 0)
            written = sorted((Path(tmp) / "text").glob("*.rpgsa"))
            self.assertTrue(written, "print --out wrote no .rpgsa file")
            for path in written:
                text = path.read_text(encoding="utf-8")
                self.assertNotIn("# starts", text)
                self.assertTrue("  page " in text or "common event " in text)


if __name__ == "__main__":
    unittest.main()
