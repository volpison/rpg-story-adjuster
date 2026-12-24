"""The plugin command list (`plugins.py` and the `plugins` command). MZ plugin command (357) parameters:
[plugin, command, text, {arguments}]; the old style (356) is one line of text."""
import tempfile
import unittest
from pathlib import Path

from rpg_story_adjuster import plugins
from rpg_story_adjuster.walker import walk_files
from tests.fixtures import project_data, write_project
from tests.test_cli import run
from tests.test_lint import END, cmd, game_map, page


def plug(plugin, command, args=None, text=None):
    return cmd(357, [plugin, command, text or command, {} if args is None else args])


def report_of(*commands, files=None):
    files = files or {"Map001.json": game_map([page(list(commands))])}
    return plugins.plugin_commands(walk_files(files))


class CountTests(unittest.TestCase):
    def test_commands_are_counted_by_plugin_and_command_most_used_first(self):
        report = report_of(plug("Zoom", "Zoom", {"Frames": "70"}), plug("Zoom", "Zoom", {"Frames": "15", "Value": "2"}),
                           plug("Zoom", "Reset"), plug("Zoom", "Zoom"), plug("Other", "Do"))
        self.assertEqual([(k.plugin, k.command, k.count) for k in report.kinds],
                         [("Zoom", "Zoom", 3), ("Other", "Do", 1), ("Zoom", "Reset", 1)])
        self.assertEqual(report.total, 5)

    def test_argument_names_are_kept_in_the_order_first_seen_and_the_first_use_is_the_example(self):
        report = report_of(plug("Zoom", "Zoom", {"Frames": "70"}), plug("Zoom", "Zoom", {"Value": "2", "Frames": "5"}))
        kind = report.kinds[0]
        self.assertEqual(kind.arguments, ["Frames", "Value"])
        self.assertEqual(kind.example, {"Frames": "70"})

    def test_places_are_the_first_few_in_the_words_of_the_lint(self):
        files = {"Map001.json": game_map(*[[page([plug("A", "b")])] for _ in range(5)])}
        kind = plugins.plugin_commands(walk_files(files)).kinds[0]
        self.assertEqual(kind.count, 5)
        self.assertEqual(kind.places, [f"Map001.json · event {n} (EV{n}) · page 1" for n in (1, 2, 3)])

    def test_the_old_style_is_counted_by_its_first_word(self):
        report = report_of(cmd(356, ["ShowHud on"]), cmd(356, ["ShowHud off"]), cmd(356, ["Zoom 2"]), cmd(356, [""]),
                           cmd(356, [5]))
        self.assertEqual([(w, n) for w, n, _ in report.mv_style],
                         [("(empty)", 2), ("ShowHud", 2), ("Zoom", 1)])
        self.assertEqual(report.kinds, ())

    def test_odd_commands_never_crash(self):
        report = report_of(cmd(357, []), cmd(357, ["P"]), cmd(357, [5, None, "x", []]), cmd(357, ["P", "c", "t", 7]),
                           cmd(357, ["a\nb", "c\x00d"]))
        self.assertEqual(report.total, 5)
        names = {(k.plugin, k.command) for k in report.kinds}
        self.assertIn(("a b", "c d"), names)                 # a line break or control character cannot break a line
        self.assertIn(("(unreadable)", "(unreadable)"), names)

    def test_only_command_lists_count_not_routes(self):
        files = {"Map001.json": game_map([page([plug("A", "b")])])}
        files["Map001.json"]["events"][1]["pages"][0]["moveRoute"]["list"] = [{"code": 357, "parameters": ["R", "r"]}]
        self.assertEqual([k.plugin for k in plugins.plugin_commands(walk_files(files)).kinds], ["A"])

    def test_no_plugin_commands(self):
        text = "\n".join(plugins.render(report_of()))
        self.assertIn("There are no plugin commands in this project.", text)


class RenderTests(unittest.TestCase):
    def test_the_table_has_counts_names_and_arguments(self):
        text = plugins.render(report_of(plug("Zoom", "Zoom", {"Frames": "70", "Value": "2"}), plug("Zoom", "Zoom")))
        self.assertIn("2 plugin commands of 1 different kinds", text[0])
        self.assertTrue(any(line.split() == ["2", "Zoom", "Zoom", "Frames,", "Value"] for line in text), text)

    def test_one_plugin_shows_each_command_with_an_example_and_places(self):
        text = "\n".join(plugins.render(report_of(plug("Zoom", "Zoom", {"Frames": "70"}), plug("Other", "Do")), "Zoom"))
        self.assertIn("Zoom: 1 uses", text)
        self.assertIn('an example: {"Frames": "70"}', text)
        self.assertIn("used in: Map001.json · event 1 (EV1) · page 1", text)
        self.assertNotIn("Other", text)

    def test_a_long_example_is_cut(self):
        text = "\n".join(plugins.render(report_of(plug("Z", "z", {"text": "x" * 2000})), "Z"))
        self.assertLess(len(text), 1200)
        self.assertIn("…", text)


class CommandTests(unittest.TestCase):
    def project(self, tmp):
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][1]["list"] = [
            plug("Zoom", "Zoom", {"Frames": "70"}), plug("Zoom", "Zoom"), cmd(356, ["Old thing"]), END]
        return write_project(Path(tmp) / "data", data)

    def test_the_command_lists_and_changes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = self.project(tmp)
            before = {p.name: p.read_bytes() for p in folder.iterdir()}
            code, out, err = run("plugins", str(folder))
            self.assertEqual((code, err), (0, ""))
            self.assertIn("2 plugin commands of 1 different kinds", out)
            self.assertIn("old style", out)
            self.assertIn("Old", out)
            self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)

    def test_one_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run("plugins", str(self.project(tmp)), "--plugin", "Zoom")
            self.assertEqual((code, err), (0, ""))
            self.assertIn("Zoom: 2 uses", out)

    def test_a_plugin_that_is_not_used_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run("plugins", str(self.project(tmp)), "--plugin", "zoom")
            self.assertEqual(code, 2)
            self.assertIn("No command of a plugin called zoom is used", err)

    def test_a_folder_that_is_no_project_says_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            code, out, err = run("plugins", tmp)
            self.assertEqual(code, 2)
            self.assertIn("does not look like", err)


if __name__ == "__main__":
    unittest.main()
