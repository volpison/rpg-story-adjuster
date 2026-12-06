import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.printer import print_file  # noqa: E402
from rpg_story_adjuster.project import ProjectError  # noqa: E402
from rpg_story_adjuster.checktext import TextCheckError  # noqa: E402
from rpg_story_adjuster.report import render_text_plan  # noqa: E402
from rpg_story_adjuster.textplan import make_text_plan  # noqa: E402
from tests import corpus  # noqa: E402
from tests.fixtures import command, project_data, write_project  # noqa: E402
from tests.test_cli import run  # noqa: E402


def files_of(folder):
    return {p.name: p.read_bytes() for p in Path(folder).iterdir() if p.is_file()}


class Base(unittest.TestCase):
    """A small project on disk, and helpers that make the text of an edit the way a person would get it:
    print the project, change the text. The change is made on the data and printed, so the tests do not depend on
    how a command is written in words; only the base line is kept from the original print."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.data = json.loads(json.dumps(project_data()))       # no list shared between two pages
        self.folder = write_project(self.root / "game" / "data", self.data)
        self.before = files_of(self.folder)
        self.texts = self.root / "text"
        self.texts.mkdir()

    def printed(self, name, data=None):
        return print_file(name, (data or self.data)[name])

    def edited(self, name, mutate):
        """The text of `name` as if the person had edited the printed text so that `mutate` was done to the data."""
        changed = copy.deepcopy(self.data)
        mutate(changed[name])
        lines = self.printed(name, changed).split("\n")
        lines[1] = self.printed(name).split("\n")[1]                 # the base line of what was printed first
        return "\n".join(lines)

    def write(self, name, text):
        path = self.texts / (name.replace(".json", "") + ".rpgsa")
        path.write_text(text, encoding="utf-8", newline="\n")
        return path

    def plan(self, *paths):
        return make_text_plan(self.folder, [str(p) for p in paths])

    def assertProjectUnchanged(self):
        self.assertEqual(files_of(self.folder), self.before)


class WhatIsPlannedTests(Base):
    def test_text_that_says_what_the_project_has_changes_nothing(self):
        path = self.write("Map001.json", self.printed("Map001.json"))
        plan = self.plan(path)
        self.assertTrue(plan.nothing_to_change)
        self.assertEqual((plan.files, plan.lists), (("Map001.json",), 3))
        self.assertEqual(plan.patches, {})
        self.assertIn("nothing to change", " ".join(render_text_plan(plan)))
        self.assertProjectUnchanged()

    def test_the_whole_corpus_printed_and_read_back_changes_nothing(self):
        """The guard that matching and printing agree about where every list is: every list of a project that
        holds every shape, unedited, is clean."""
        folder = corpus.write_corpus(self.root / "corpus" / "data")
        data = corpus.project_data()
        for name, value in data.items():
            (self.texts / (name.replace(".json", "") + ".rpgsa")).write_text(print_file(name, value), encoding="utf-8")
        plan = make_text_plan(folder, [str(self.texts)])
        self.assertTrue(plan.nothing_to_change, plan.refusals)
        self.assertEqual(len(plan.files), 3)

    def test_an_edit_inside_a_list_is_planned_as_that_list_and_nothing_else(self):
        def edit(value):
            value["events"][1]["pages"][1]["list"].insert(1, command(121, [30, 30, 0]))
        path = self.write("Map001.json", self.edited("Map001.json", edit))
        plan = self.plan(path)
        self.assertTrue(plan.ok, plan.refusals)
        self.assertEqual([c.label for c in plan.changes], ["Map001.json · event 1 (Innkeeper) · page 2"])
        change = plan.changes[0]
        self.assertEqual((change.added, change.removed), (1, 0))
        self.assertTrue(any(line.startswith("+ ") and "switch 30" in line for line in change.diff))
        self.assertEqual(change.path, ("events", 1, "pages", 1, "list"))
        self.assertEqual(len(change.new), len(change.old) + 1)
        self.assertEqual(list(plan.patches), ["Map001.json"])
        self.assertEqual(len(plan.patches["Map001.json"]), 1)
        self.assertProjectUnchanged()

    def test_a_removed_and_a_changed_line_are_counted(self):
        def edit(value):
            page = value["events"][1]["pages"][0]["list"]
            page[1] = command(122, [5, 5, 0, 0, 9], 1)               # a different variable operation
            del page[2:5]                                              # the route and its steps
        plan = self.plan(self.write("Map001.json", self.edited("Map001.json", edit)))
        self.assertTrue(plan.ok, plan.refusals)
        change = plan.changes[0]
        self.assertGreaterEqual(change.removed, 2)
        self.assertGreaterEqual(change.added, 1)
        self.assertEqual(sum(line.startswith("+ ") for line in change.diff), change.added)
        self.assertEqual(sum(line.startswith("- ") for line in change.diff), change.removed)

    def test_common_events_and_troops_are_planned_too(self):
        common = self.write("CommonEvents.json", self.edited(
            "CommonEvents.json", lambda v: v[1]["list"].insert(0, command(125, [0, 0, 7]))))
        troops = self.write("Troops.json", self.edited(
            "Troops.json", lambda v: v[1]["pages"][0]["list"].insert(0, command(121, [6, 6, 0]))))
        plan = self.plan(common, troops)
        self.assertTrue(plan.ok, plan.refusals)
        self.assertEqual([c.label for c in plan.changes],
                         ["CommonEvents.json · common event 1 (Heal)", "Troops.json · troop 1 (Slimes) · page 1"])
        self.assertEqual(sorted(plan.patches), ["CommonEvents.json", "Troops.json"])

    def test_a_folder_of_texts_is_read_like_its_files(self):
        self.write("Map001.json", self.edited(
            "Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(0, command(121, [9, 9, 0]))))
        self.write("Troops.json", self.printed("Troops.json"))
        plan = self.plan(self.texts)
        self.assertTrue(plan.ok, plan.refusals)
        self.assertEqual((len(plan.files), len(plan.changes)), (2, 1))

    def test_a_partial_text_leaves_the_other_events_and_pages_alone(self):
        """The text keeps only event 3; event 1 is not in it, so it is not planned (and never deleted)."""
        def edit(value):
            value["events"][2]["pages"][0]["list"].insert(0, command(121, [9, 9, 0]))
        full = self.edited("Map001.json", edit)
        lines = full.split("\n")
        start = lines.index("event 1 \"Innkeeper\"")
        stop = lines.index("end event", start) + 1
        partial = "\n".join(lines[:start] + lines[stop:])
        plan = self.plan(self.write("Map001.json", partial))
        self.assertTrue(plan.ok, plan.refusals)
        self.assertEqual([c.label for c in plan.changes], ["Map001.json · event 3 · page 1"])
        self.assertEqual(plan.lists, 1)

    def test_a_change_to_a_tile_after_printing_does_not_make_the_text_old(self):
        path = self.write("Map001.json", self.edited(
            "Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(0, command(121, [9, 9, 0]))))
        moved = copy.deepcopy(self.data)
        moved["Map001.json"]["data"][0] = 99
        moved["Map001.json"]["events"][1]["x"] = 20
        write_project(self.folder, moved)
        plan = self.plan(path)
        self.assertTrue(plan.ok, plan.refusals)
        self.assertEqual(len(plan.changes), 1)

    def test_a_list_that_is_a_raw_list_in_the_text_is_compared_as_it_is(self):
        folder = corpus.write_corpus(self.root / "corpus" / "data")
        value = corpus.project_data()["Map001.json"]
        text = print_file("Map001.json", value)
        self.assertIn("raw list", text)
        path = self.write("Map001.json", text)
        self.assertTrue(make_text_plan(folder, [str(path)]).nothing_to_change)


class WhatIsRefusedTests(Base):
    def refused(self, *paths):
        plan = self.plan(*paths)
        self.assertFalse(plan.ok)
        self.assertEqual((plan.changes, plan.patches, plan.signatures), ((), {}, {}))
        self.assertProjectUnchanged()
        return " ".join(plan.refusals)

    def test_a_mistake_in_a_text_is_reported_with_its_line_and_column_and_stops_everything(self):
        good = self.write("Troops.json", self.printed("Troops.json"))
        text = self.printed("Map001.json").replace("set variable", "sett variable", 1)
        bad = self.write("Map001.json", text)
        said = self.refused(good, bad)
        self.assertRegex(said, r"Map001\.rpgsa:\d+:\d+: ")
        self.assertNotIn("Troops", said)

    def test_a_text_without_a_base_line_is_refused_with_what_to_do(self):
        lines = self.printed("Map001.json").split("\n")
        self.assertTrue(lines[1].startswith("#! base"))
        said = self.refused(self.write("Map001.json", "\n".join(lines[:1] + lines[2:])))
        self.assertIn("no `#! base` line", said)
        self.assertIn("Print the file again", said)

    def test_a_project_that_changed_since_printing_refuses_the_text(self):
        path = self.write("Map001.json", self.printed("Map001.json"))
        later = copy.deepcopy(self.data)
        later["Map001.json"]["events"][1]["pages"][1]["list"].insert(0, command(121, [31, 31, 0]))
        write_project(self.folder, later)
        self.before = files_of(self.folder)
        said = self.refused(path)
        self.assertIn("Map001.json has changed since", said)
        self.assertIn("undo that change", said)

    def test_a_renumbering_after_printing_is_also_a_change(self):
        from rpg_story_adjuster.apply import apply_plan
        from rpg_story_adjuster.plan import make_plan
        from rpg_story_adjuster.project import read_snapshot
        path = self.write("Map001.json", self.printed("Map001.json"))
        snap = read_snapshot(self.folder)
        apply_plan(self.folder, make_plan(snap.walk, [("switch", 24, 90)], snap.limits, snap.signatures))
        self.before = files_of(self.folder)
        self.assertIn("has changed since", self.refused(path))

    def test_an_event_that_the_project_does_not_have_is_refused(self):
        text = self.printed("Map001.json").replace('event 3 ""', 'event 8 ""')
        said = self.refused(self.write("Map001.json", text))
        self.assertIn("has no event 8", said)
        self.assertIn("cannot add one", said)

    def test_a_page_that_the_event_does_not_have_is_refused(self):
        text = self.printed("Map001.json").replace("  page 2\n", "  page 3\n", 1)
        said = self.refused(self.write("Map001.json", text))
        self.assertIn("event 1 of Map001.json has no page 3", said)

    def test_a_changed_name_is_refused_and_says_both_names(self):
        text = self.printed("Map001.json").replace('event 1 "Innkeeper"', 'event 1 "Landlord"')
        said = self.refused(self.write("Map001.json", text))
        self.assertIn('"Innkeeper" in the project', said)
        self.assertIn('"Landlord" in the text', said)

    def test_a_refused_plan_carries_nothing_from_the_files_that_passed(self):
        good = self.write("Troops.json", self.edited(
            "Troops.json", lambda v: v[1]["pages"][0]["list"].insert(0, command(121, [6, 6, 0]))))
        bad = self.write("Map001.json", self.printed("Map001.json").replace('event 3 ""', 'event 8 ""'))
        plan = self.plan(good, bad)
        self.assertFalse(plan.ok)
        self.assertEqual((plan.changes, plan.patches, plan.signatures, plan.files), ((), {}, {}, ()))

    def test_a_file_the_strict_reader_refuses_is_refused_even_when_nothing_changes(self):
        path = self.write("Map001.json", self.printed("Map001.json"))
        raw = (self.folder / "Map001.json").read_bytes()
        (self.folder / "Map001.json").write_bytes(raw.replace(b'"width":3', b'"width":3,"width":3', 1))
        self.before = files_of(self.folder)
        self.assertIn("cannot be read strictly", self.refused(path))

    def test_every_refusal_of_a_file_is_listed_not_only_the_first(self):
        text = (self.printed("Map001.json").replace('event 1 "Innkeeper"', 'event 1 "X"')
                .replace('event 3 ""', 'event 8 ""'))
        plan = self.plan(self.write("Map001.json", text))
        self.assertEqual(len(plan.refusals), 2)

    def test_two_texts_for_one_file_are_refused(self):
        a = self.write("Map001.json", self.printed("Map001.json"))
        b = self.texts / "again.rpgsa"
        b.write_text(self.printed("Map001.json"), encoding="utf-8")
        self.assertIn("both hold Map001.json", self.refused(a, b))

    def test_a_file_the_project_does_not_have_is_refused(self):
        text = self.printed("Map001.json").replace('file "Map001.json"', 'file "Map044.json"')
        self.assertIn("no Map044.json", self.refused(self.write("Map001.json", text)))

    def test_a_file_that_has_no_events_to_change_is_refused(self):
        text = self.printed("Map001.json").replace('file "Map001.json"', 'file "System.json"')
        self.assertIn("no System.json", self.refused(self.write("Map001.json", text)))

    def test_a_data_file_the_strict_reader_refuses_is_refused_now_and_not_when_applying(self):
        path = self.write("Map001.json", self.edited(
            "Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(0, command(121, [9, 9, 0]))))
        raw = (self.folder / "Map001.json").read_bytes()
        (self.folder / "Map001.json").write_bytes(raw.replace(b'"width":3', b'"width":3,"width":3', 1))
        self.before = files_of(self.folder)
        self.assertIn("Map001.json", self.refused(path))

    def test_a_project_file_that_is_not_json_is_refused(self):
        path = self.write("Map001.json", self.printed("Map001.json"))
        (self.folder / "Map001.json").write_bytes(b"{not json")
        self.before = files_of(self.folder)
        self.assertIn("is not valid JSON", self.refused(path))


class WarningsTests(Base):
    def setUp(self):
        super().setUp()
        (self.folder / "System.json").write_bytes(json.dumps(
            {"gameTitle": "T", "switches": [None, "a", "b"], "variables": [None, "v"]}).encode())
        self.before = files_of(self.folder)

    def warnings(self, name, mutate):
        plan = self.plan(self.write(name, self.edited(name, mutate)))
        self.assertTrue(plan.ok, plan.refusals)
        self.assertProjectUnchanged()
        return [w for c in plan.changes for w in c.warnings]

    def test_a_new_use_of_a_number_past_the_games_last_is_a_warning_that_does_not_block(self):
        got = self.warnings("Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(
            0, command(121, [30, 30, 0])))
        self.assertEqual(got, ["uses switch 30, but the game's last switch is 2 (the engine ignores it)."])

    def test_a_use_that_was_already_there_is_not_repeated(self):
        # the project's own switch 24 (past the limit of 2) is in the list already; the edit leaves it
        got = self.warnings("Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(
            0, command(122, [1, 1, 0, 0, 3])))
        self.assertEqual(got, [])

    def test_a_call_to_a_common_event_the_project_does_not_have_is_a_warning(self):
        got = self.warnings("Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(
            0, command(117, [99])))
        self.assertEqual(got, ["calls common event 99, which the project does not have."])

    def test_a_call_to_a_common_event_that_exists_is_not(self):
        self.assertEqual(self.warnings("Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(
            0, command(117, [1]))), [])

    def test_a_new_switch_step_in_a_movement_route_is_checked_like_any_switch(self):
        route = {"list": [{"code": 27, "indent": None, "parameters": [30]}, {"code": 0}], "repeat": False,
                 "skippable": False, "wait": True}

        def add(v):
            v["events"][2]["pages"][0]["list"][:0] = [command(205, [-1, route]),
                                                      command(505, [route["list"][0]])]
        self.assertEqual(self.warnings("Map001.json", add),
                         ["uses switch 30, but the game's last switch is 2 (the engine ignores it)."])

    def test_the_report_shows_the_warning_under_its_list(self):
        plan = self.plan(self.write("Map001.json", self.edited("Map001.json", lambda v: v["events"][2]["pages"][0][
            "list"].insert(0, command(117, [99])))))
        text = "\n".join(render_text_plan(plan))
        self.assertIn("Warning: this list calls common event 99", text)
        self.assertIn("Nothing in your project was changed.", text)


class LongRefusalListTests(Base):
    def test_a_folder_of_old_texts_is_reported_briefly_with_the_way_out(self):
        for number in range(1, 13):                                  # twelve old texts, none with a base line
            (self.folder / f"Map{number:03d}.json").write_bytes((self.folder / "Map001.json").read_bytes())
            lines = self.printed("Map001.json").split("\n")
            (self.texts / f"Map{number:03d}.rpgsa").write_text(
                "\n".join(lines[:1] + lines[2:]).replace("Map001.json", f"Map{number:03d}.json"), encoding="utf-8")
        plan = self.plan(self.texts)
        self.assertEqual(len(plan.refusals), 12)
        out = render_text_plan(plan)
        self.assertEqual(sum("no `#! base` line, so" in line for line in out), 8)
        self.assertIn("  ... and 4 more, most likely for the same reason.", out)
        self.assertTrue(any("older version of the tool" in line for line in out))


class CommandLineTests(Base):
    def test_plan_text_prints_the_preview_and_exits_0(self):
        path = self.write("Map001.json", self.edited(
            "Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(0, command(121, [9, 9, 0]))))
        code, out, err = run("plan-text", str(self.folder), str(path))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("1 command list would change:", out)
        self.assertIn("Map001.json · event 3 · page 1: 1 added, 0 removed", out)
        self.assertIn("    + set switch 9 = ON", out)
        self.assertProjectUnchanged()

    def test_a_refusal_exits_1_and_says_what_to_do(self):
        path = self.write("Map001.json", self.printed("Map001.json").replace("end file", "end fil"))
        code, out, _ = run("plan-text", str(self.folder), str(path))
        self.assertEqual(code, 1)
        self.assertIn("These texts cannot be applied:", out)
        self.assertIn("Map001.rpgsa:", out)

    def test_nothing_to_change_exits_0(self):
        path = self.write("Map001.json", self.printed("Map001.json"))
        code, out, _ = run("plan-text", str(self.folder), str(path))
        self.assertEqual(code, 0)
        self.assertIn("nothing to change", out)

    def test_a_folder_that_is_not_a_project_or_a_path_that_is_not_there_exits_2(self):
        path = self.write("Map001.json", self.printed("Map001.json"))
        code, _, err = run("plan-text", str(self.root), str(path))
        self.assertEqual(code, 2)
        self.assertIn("does not look like an RPG Maker MZ project", err)
        code, _, err = run("plan-text", str(self.folder), str(self.root / "missing.rpgsa"))
        self.assertEqual(code, 2)
        self.assertIn("is not a file or a folder", err)

    def test_the_project_folder_can_be_given_instead_of_its_data_folder(self):
        path = self.write("Map001.json", self.printed("Map001.json"))
        self.assertEqual(run("plan-text", str(self.folder.parent), str(path))[0], 0)

    def test_the_library_raises_for_a_bad_project_or_path(self):
        with self.assertRaises(ProjectError):
            make_text_plan(self.root, [str(self.texts)])
        with self.assertRaises(TextCheckError):
            make_text_plan(self.folder, [str(self.texts)])          # a folder with no .rpgsa file


class PreviewTests(Base):
    def test_a_long_preview_is_cut_and_says_how_much_is_left(self):
        def edit(value):
            value["events"][2]["pages"][0]["list"][:0] = [command(121, [1 + i % 2, 1 + i % 2, 0]) for i in range(60)]
        plan = self.plan(self.write("Map001.json", self.edited("Map001.json", edit)))
        lines = render_text_plan(plan)
        self.assertTrue(any("... and 2" in line and "more lines" in line for line in lines), lines)
        self.assertEqual(plan.changes[0].added, 60)


if __name__ == "__main__":
    unittest.main()
