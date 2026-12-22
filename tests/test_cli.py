import contextlib
import io
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import cli  # noqa: E402
from rpg_story_adjuster.report import render  # noqa: E402
from rpg_story_adjuster.scan import SWITCH, VARIABLE, scan  # noqa: E402
from rpg_story_adjuster.walker import walk_files  # noqa: E402
from tests.fixtures import command, project_data, route_step, write_project  # noqa: E402


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(argv))
        except SystemExit as e:                    # argparse exits on a usage error
            code = e.code
    return code, out.getvalue(), err.getvalue()


class ReportTests(unittest.TestCase):
    def test_a_hit_is_a_sentence_a_person_can_follow(self):
        lines = render(scan(walk_files(project_data()), VARIABLE, 4))
        self.assertEqual(lines[0], "Variable 4 is used in 2 places, in 1 file:")
        self.assertIn("Map001.json", lines)
        self.assertIn("  event 1 (Innkeeper) · page 1 · command 1 · Conditional Branch: tests it", lines)
        self.assertIn("  event 1 (Innkeeper) · page 1 · command 2 · Control Variables: sets it", lines)

    def test_nothing_found_says_where_it_looked(self):
        lines = render(scan(walk_files(project_data()), SWITCH, 999))
        self.assertEqual(lines[0], "Switch 999 was not found in any place that was searched.")
        self.assertTrue(any(line.startswith("Looked at 16 commands in 5 command lists and 4 movement routes.") for line in lines))

    def test_a_range_is_listed_apart_with_the_reason(self):
        data = project_data()
        data["Troops.json"][1]["pages"][0]["list"][0]["parameters"] = [1, 9, 0]
        lines = render(scan(walk_files(data), SWITCH, 5))
        text = "\n".join(lines)
        self.assertIn("also inside a range of several IDs in 1 place", text)
        self.assertIn("Control Switches: IDs 1 to 9", text)

    def test_the_report_always_says_what_was_not_searched(self):
        text = "\n".join(render(scan(walk_files(project_data()), SWITCH, 24)))
        self.assertNotIn("Set Movement Route", text)                   # routes are read now
        self.assertIn("Not searched in this version: scripts that reach", text)
        self.assertNotIn("Movement Route (continued)", text)           # 505 only repeats the 205

    def test_unknown_codes_and_problems_are_in_the_report(self):
        data = project_data()
        # (event 3 shares this page's command list in the fixture, so the code is seen twice)
        data["Map001.json"]["events"][1]["pages"][1]["list"].insert(0, {"code": 9999, "indent": 0, "parameters": []})
        data["CommonEvents.json"][1]["list"].append(7)
        text = "\n".join(render(scan(walk_files(data), SWITCH, 24)))
        self.assertIn("Commands this version does not know, so they were not looked at: 2 x code 9999.", text)
        self.assertIn("Could not read: CommonEvents.json at 1/list/2: is not a command, so it was skipped", text)


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = write_project(Path(self._tmp.name) / "data")

    def test_scan_a_switch(self):
        code, out, err = run("scan", str(self.project), "--switch", "24")
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.startswith("Switch 24 is used in 2 places, in 1 file:"))

    def test_scan_a_variable_through_the_project_folder(self):
        code, out, _ = run("scan", str(self.project.parent), "--variable", "4")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("Variable 4 is used in 2 places, in 1 file:"))

    def test_not_a_project_says_what_to_do_and_exits_2(self):
        code, out, err = run("scan", str(self.project.parent / "nowhere"), "--switch", "1")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("does not look like an RPG Maker MZ project", err)

    def test_numbers_start_at_one(self):
        code, _, err = run("scan", str(self.project), "--switch", "0")
        self.assertEqual(code, 2)
        self.assertIn("starts at 1", err)

    def test_one_of_switch_or_variable_is_required(self):
        code, _, err = run("scan", str(self.project))
        self.assertEqual(code, 2)
        self.assertIn("--switch", err)
        code, _, _ = run("scan", str(self.project), "--switch", "1", "--variable", "1")
        self.assertEqual(code, 2)

    def test_no_command_prints_help(self):
        code, out, _ = run()
        self.assertEqual(code, 0)
        self.assertIn("scan", out)

    def test_nothing_in_the_project_is_changed(self):
        before = {p.name: p.read_bytes() for p in self.project.iterdir()}
        run("scan", str(self.project), "--switch", "24")
        self.assertEqual({p.name: p.read_bytes() for p in self.project.iterdir()}, before)

    def test_a_console_that_cannot_show_a_name_does_not_crash(self):
        data = project_data()
        data["Map001.json"]["events"][1]["name"] = "ホテル"
        write_project(self.project, data)
        raw = io.BytesIO()
        ascii_out = io.TextIOWrapper(raw, encoding="ascii", errors="strict")
        with contextlib.redirect_stdout(ascii_out):
            code = cli.main(["scan", str(self.project), "--switch", "24"])
            ascii_out.flush()
        self.assertEqual(code, 0)
        self.assertIn(b"event 1 (???)", raw.getvalue())



class ScriptReportTests(unittest.TestCase):
    def test_scripts_texts_and_dynamic_references_are_listed_apart(self):
        from tests.test_scan import walk_of
        from tests.fixtures import command
        w = walk_of(command(355, ["$gameVariables.setValue(4, 1);"]), command(401, ["\\V[4] gold"]),
                    command(355, ["// $gameVariables.value(4)"]), command(355, ["$gameVariables.value(n)"]))
        text = "\n".join(render(scan(w, VARIABLE, 4)))
        self.assertIn("Variable 4 is not held in any command slot, but other places use it", text)
        self.assertIn("named in 2 script places and 1 message text place", text)
        self.assertIn("sets it", text)
        self.assertIn("shows its value", text)
        self.assertIn("(inside a comment, so it may not run)", text)
        self.assertIn("may or may not be Variable 4", text)

    def test_a_dynamic_reference_in_a_comment_says_so(self):
        from tests.test_scan import walk_of
        from tests.fixtures import command
        text = "\n".join(render(scan(walk_of(command(355, ["// $gameVariables.value(n)"])), VARIABLE, 4)))
        self.assertIn("(inside a comment, so it may not run)", text)


    def test_conditions_are_listed_in_their_own_section(self):
        from tests.test_scan import ConditionTests
        text = "\n".join(render(scan(ConditionTests().walk(), SWITCH, 7)))
        self.assertIn("Switch 7 is not held in any command slot, but other places use it", text)
        self.assertIn("Switch 7 is also a condition or trigger in 4 places:", text)
        self.assertIn("common event trigger (parallel)", text)
        self.assertIn("action condition (switch)", text)
        self.assertNotIn("page conditions, enemy action", text)


    def test_route_hits_say_step_not_command(self):
        from tests.test_scan import RouteTests, walk_of
        from tests.fixtures import command, route_step
        route = RouteTests().route(route_step(27, [11]), route_step(45, ["$gameSwitches.setValue(11, true)"]))
        text = "\n".join(render(scan(walk_of(command(205, [-1, route])), SWITCH, 11)))
        self.assertIn("step 1 · Switch ON (movement route step): sets it", text)
        self.assertIn("step 2 · Script (movement route step): sets it", text)
        self.assertNotIn("not read yet", text)


class PlanCommandTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = write_project(Path(self._tmp.name) / "data")

    def test_a_plan_is_a_preview_that_says_nothing_was_changed(self):
        before = {p.name: p.read_bytes() for p in self.project.iterdir()}
        code, out, err = run("plan", str(self.project), "--switch", "24:90")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Plan: switch 24 -> 90", out)
        self.assertIn("This is a preview. Nothing in your project was changed.", out)
        self.assertIn("2 places would change (4 numbers), in 1 file:", out)
        self.assertEqual(out.count("Control Switches (first and last number of a range of one): switch 24 -> 90"), 2)
        self.assertEqual({p.name: p.read_bytes() for p in self.project.iterdir()}, before)

    def test_a_conflict_exits_1_and_explains(self):
        code, out, _ = run("plan", str(self.project), "--variable", "4:5", "--switch", "24:28")
        self.assertEqual(code, 1)
        self.assertIn("This plan cannot be applied:", out)
        self.assertIn("Switch 28 is already used", out)
        self.assertNotIn("would change (", out)

    def test_batch_pairs(self):
        code, out, _ = run("plan", str(self.project), "--switch", "24:90", "--variable", "4:91")
        self.assertEqual(code, 0)
        self.assertIn("Plan: switch 24 -> 90, variable 4 -> 91", out)

    def test_bad_arguments_exit_2_with_a_sentence(self):
        for argv, text in ((("--switch", "24-90"), "OLD:NEW"), (("--switch", "x:1"), "OLD:NEW"), ((), "at least one")):
            with self.subTest(argv=argv):
                code, out, err = run("plan", str(self.project), *argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(text, err)

    def test_not_a_project(self):
        code, _, err = run("plan", str(self.project.parent / "nowhere"), "--switch", "1:2")
        self.assertEqual(code, 2)
        self.assertIn("does not look like an RPG Maker MZ project", err)


class PlanInputTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = write_project(Path(self._tmp.name) / "data")

    def test_odd_digits_and_huge_numbers_are_a_command_mistake_not_a_traceback(self):
        for value in ("\u00b2:47", "10:\u0664\u0667", "1" * 5000 + ":2", "10:" + "9" * 5000, ":", "1:", ":1", "-1:2"):
            with self.subTest(value=value[:12]):
                code, out, err = run("plan", str(self.project), "--switch", value)
                self.assertEqual((code, out), (2, ""))
                self.assertIn("OLD:NEW", err)

    def test_a_number_beyond_what_the_game_can_read_is_refused_not_planned(self):
        code, out, _ = run("plan", str(self.project), "--switch", "24:9007199254740992")
        self.assertEqual(code, 1)
        self.assertIn("too large", out)

    def test_an_unreadable_map_is_said_in_the_plan_and_needs_confirmation(self):
        (self.project / "Map002.json").write_bytes(b"{not json")
        code, out, _ = run("plan", str(self.project), "--switch", "24:90")
        self.assertEqual(code, 0)
        self.assertIn("The search behind this plan was not complete", out)
        self.assertIn("Could not read: Map002.json", out)
        self.assertEqual(out.count("Could not read: Map002.json"), 1)
        self.assertIn("was built from an incomplete search, so it will ask you to confirm first.", out)

    def test_a_valid_project_has_no_search_warning(self):
        _, out, _ = run("plan", str(self.project), "--switch", "24:90")
        self.assertNotIn("not complete", out)
        self.assertNotIn("Could not read", out)
        self.assertNotIn("confirm", out)

    def test_the_route_copies_are_in_the_preview(self):
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][0]["list"][2]["parameters"][1]["list"].insert(0, route_step(27, [70]))
        data["Map001.json"]["events"][1]["pages"][0]["list"].insert(3, command(505, [route_step(27, [70])], 1))
        write_project(self.project, data)
        _, out, _ = run("plan", str(self.project), "--switch", "70:90")
        self.assertIn("Switch ON (movement route step): switch 70 -> 90", out)
        self.assertIn("Movement Route (continued), the editor's copy of step 1: switch 70 -> 90", out)



class ApplyCommandTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.project = write_project(Path(self._tmp.name) / "data")
        self.before = {p.name: p.read_bytes() for p in self.project.iterdir()}

    def files(self):
        return {p.name: p.read_bytes() for p in self.project.iterdir() if p.is_file()}

    def test_apply_then_undo(self):
        code, out, err = run("apply", str(self.project), "--switch", "24:90")
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Done: 4 numbers changed in 1 file (Map001.json).", out)
        self.assertIn("Checked after writing", out)
        self.assertIn("Backup of the originals:", out)
        self.assertNotEqual(self.files()["Map001.json"], self.before["Map001.json"])
        code, out, err = run("undo", str(self.project))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Undone: operation", out)
        self.assertEqual(self.files(), self.before)

    def test_a_refused_plan_writes_nothing_and_exits_1(self):
        code, out, _ = run("apply", str(self.project), "--switch", "24:28")
        self.assertEqual(code, 1)
        self.assertIn("This plan cannot be applied:", out)
        self.assertEqual(self.files(), self.before)
        self.assertFalse((self.project / ".story-adjuster").exists())

    def test_unedited_uses_need_the_confirm_flag(self):
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][1]["list"].insert(0, command(355, ["$gameSwitches.value(24)"]))
        write_project(self.project, data)
        before = self.files()
        code, out, err = run("apply", str(self.project), "--switch", "24:90")
        self.assertEqual(code, 1)
        self.assertIn("needs your confirmation", err)
        self.assertIn("--confirm", err)
        self.assertEqual(self.files(), before)
        code, out, err = run("apply", str(self.project), "--switch", "24:90", "--confirm")
        self.assertEqual((code, err), (0, ""))

    def test_undo_with_nothing_to_undo_exits_1(self):
        code, out, err = run("undo", str(self.project))
        self.assertEqual((code, out), (1, ""))
        self.assertIn("nothing to undo", err)

    def test_usage_mistakes_exit_2(self):
        self.assertEqual(run("apply", str(self.project))[0], 2)
        self.assertEqual(run("apply", str(self.project), "--switch", "x")[0], 2)
        self.assertEqual(run("apply", str(self.project.parent / "nowhere"), "--switch", "1:2")[0], 2)
        self.assertEqual(run("undo", str(self.project.parent / "nowhere"))[0], 2)
        self.assertEqual(self.files(), self.before)


class QuoteTests(unittest.TestCase):
    def test_a_path_with_spaces_is_one_argument(self):
        self.assertEqual(cli._quote("D:\\My Games\\Game Copy", windows=True), '"D:\\My Games\\Game Copy"')
        self.assertEqual(cli._quote("D:\\Games\\Copy", windows=True), "D:\\Games\\Copy")
        self.assertEqual(cli._quote("/home/me/Game Copy", windows=False), "'/home/me/Game Copy'")
        self.assertEqual(cli._quote("/home/me/it's; rm", windows=False), "'/home/me/it'\"'\"'s; rm'")
        self.assertEqual(cli._quote("/home/me/game", windows=False), "/home/me/game")

    def test_the_undo_hint_can_be_pasted_back(self):
        import shlex
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        project = write_project(Path(tmp.name) / "Game Copy" / "data")
        _, out, _ = run("apply", str(project.parent), "--switch", "24:90")
        hint = [line for line in out.splitlines() if line.startswith("To put everything back:")][0]
        if sys.platform != "win32":
            words = shlex.split(hint.split(": ", 1)[1])
            self.assertEqual(words[-1], str(project.parent))
            code, out2, _ = run(*words[3:])
            self.assertEqual(code, 0)


class LintCommandTests(unittest.TestCase):
    def project_with_a_leak(self, tmp):
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][1]["list"] = [
            command(231, [5, "Pic", 0, 0, 0, 0, 100, 100, 255, 0]),
            command(231, [6, "Pic", 0, 0, 0, 0, 100, 100, 255, 0]),
            command(235, [5]), command(0, [])]
        return write_project(Path(tmp) / "data", data)

    def test_lint_lists_what_to_look_at_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.project_with_a_leak(tmp)
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            code, out, err = run("lint", str(folder))
            self.assertEqual((code, err), (0, ""))
            self.assertIn("pictures-partly-erased", out)
            self.assertIn("picture-never-erased", out)
            self.assertIn("nothing was changed", out)
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)

    def test_lint_can_be_narrowed_to_one_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.project_with_a_leak(tmp)
            code, out, err = run("lint", str(folder), "--file", "Map001.json")
            self.assertIn("Map001.json", out)
            code, out, err = run("lint", str(folder), "--file", "CommonEvents.json")
            self.assertIn("Nothing to look at", out)

    def test_lint_of_a_file_that_is_not_in_the_project_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.project_with_a_leak(tmp)
            code, out, err = run("lint", str(folder), "--file", "Map999.json")
            self.assertEqual((code, out), (2, ""))
            self.assertIn("Map999.json is not a data file of this project", err)

    def test_lint_of_a_file_that_cannot_be_read_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.project_with_a_leak(tmp)
            (folder / "Map001.json").write_text("{ not json", encoding="utf-8")
            code, out, err = run("lint", str(folder), "--file", "Map001.json")
            self.assertEqual((code, out), (2, ""))
            self.assertIn("Map001.json could not be read", err)
            self.assertNotIn("is not a data file", err)

    def test_lint_with_an_empty_file_name_is_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.project_with_a_leak(tmp)
            code, out, err = run("lint", str(folder), "--file", "")
            self.assertEqual((code, out), (2, ""))
            self.assertIn("is not a data file of this project", err)

    def test_lint_of_a_folder_that_is_no_project_says_what_to_do(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run("lint", tmp)
            self.assertEqual(code, 2)
            self.assertIn("does not look like an RPG Maker MZ project", err)


if __name__ == "__main__":
    unittest.main()
