"""`plugins` with the plugin effects file: finding it, the Touches column, and --template."""
import json
import tempfile
import unittest
from pathlib import Path

from rpg_story_adjuster import plugineffects as pe
from rpg_story_adjuster import plugins
from rpg_story_adjuster.walker import walk_files
from tests.fixtures import project_data, write_project
from tests.test_cli import run
from tests.test_lint import cmd, game_map, page

PLUGINS_JS = 'var $plugins =\n[{"name":"Zoom","status":true},{"name":"Pics","status":true}];\n'


def plug(plugin, command, args=None):
    return cmd(357, [plugin, command, "", args or {}])


EFFECTS = {"file_type": pe.FILE_TYPE, "schema_version": 1, "min_reader_version": 1, "plugins": {
    "Zoom": {"commands": {"Zoom": {"touches": [], "note": "only the camera"}}},
    "Pics": {"commands": {"erase": {"touches": ["pictures", "variables"]}}}}}


class Project(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name) / "game"
        self.root.mkdir()
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][1]["list"] = [
            plug("Zoom", "Zoom", {"ZoomValue": "2"}), plug("Pics", "erase", {"id": "3"}), plug("Pics", "other"),
            cmd(0, [])]
        self.data = write_project(self.root / "data", data)
        (self.root / "js").mkdir()
        (self.root / "js" / "plugins.js").write_text(PLUGINS_JS, encoding="utf-8")
        self.elsewhere = Path(self._tmp.name) / "notes"
        self.elsewhere.mkdir()

    def write_effects(self, where, data=None):
        where.write_text(json.dumps(data or EFFECTS), encoding="utf-8")
        return where


class FindingTests(Project):
    def test_without_a_file_nothing_changes(self):
        code, out, err = run("plugins", str(self.data))
        self.assertEqual(code, 0, err)
        self.assertNotIn("Plugin effects", out)
        self.assertNotIn("Touches", out)

    def test_the_file_in_the_project_folder_is_found_and_named(self):
        path = self.write_effects(self.root / pe.FILE_NAME)
        code, out, err = run("plugins", str(self.data))
        self.assertEqual(code, 0, err)
        self.assertTrue(out.startswith(f"Plugin effects: read from {path} (2 commands declared)."))
        self.assertIn("Touches", out)
        self.assertIn("pictures, variables", out)
        self.assertIn("nothing", out)
        self.assertIn("unknown", out)
        self.assertIn("1 of 3 kinds", out)

    def test_the_project_folder_can_be_given_instead_of_the_data_folder(self):
        self.write_effects(self.root / pe.FILE_NAME)
        code, out, _ = run("plugins", str(self.root))
        self.assertEqual(code, 0)
        self.assertIn("Plugin effects: read from", out)

    def test_an_explicit_file_wins_and_the_file_in_the_folder_is_not_looked_at(self):
        (self.root / pe.FILE_NAME).write_text("broken", encoding="utf-8")
        mine = self.write_effects(self.elsewhere / "mine.json")
        code, out, err = run("plugins", str(self.data), "--plugin-effects", str(mine))
        self.assertEqual(code, 0, err)
        self.assertIn(f"read from {mine}", out)

    def test_no_plugin_effects_ignores_even_a_broken_file(self):
        (self.root / pe.FILE_NAME).write_text("broken", encoding="utf-8")
        code, out, err = run("plugins", str(self.data), "--no-plugin-effects")
        self.assertEqual(code, 0, err)
        self.assertNotIn("Touches", out)

    def test_a_broken_file_stops_the_run_with_a_plain_message(self):
        (self.root / pe.FILE_NAME).write_text("broken", encoding="utf-8")
        code, out, err = run("plugins", str(self.data))
        self.assertEqual(code, 2)
        self.assertEqual(out, "")
        self.assertIn("is not valid JSON", err)
        self.assertNotIn("Traceback", err)

    def test_a_missing_explicit_file_stops_the_run(self):
        code, _, err = run("plugins", str(self.data), "--plugin-effects", str(self.elsewhere / "nope.json"))
        self.assertEqual(code, 2)
        self.assertIn("not a file", err)

    def test_the_options_exclude_each_other(self):
        code, _, _ = run("plugins", str(self.data), "--no-plugin-effects", "--plugin-effects", "x.json")
        self.assertEqual(code, 2)

    def test_one_plugin_shows_what_the_file_says_and_its_note(self):
        self.write_effects(self.root / pe.FILE_NAME)
        code, out, _ = run("plugins", str(self.data), "--plugin", "Zoom")
        self.assertEqual(code, 0)
        self.assertIn("touches (your plugin effects file): nothing", out)
        self.assertIn("note (your file): only the camera", out)


class RenderTests(unittest.TestCase):
    def report(self, *commands):
        files = {"Map001.json": game_map([page(list(commands) + [cmd(0, [])])])}
        return plugins.plugin_commands(walk_files(files))

    def test_a_very_long_command_name_is_still_found_in_the_file(self):
        long_name = "c" * 90
        report = self.report(plug("P", long_name))
        effects = pe.parse_plugin_effects(json.dumps({
            "file_type": pe.FILE_TYPE, "schema_version": 1,
            "plugins": {"P": {"commands": {long_name: {"touches": ["music"]}}}}}))
        self.assertIn("music", "\n".join(plugins.render(report, None, None, effects)))

    def test_two_raw_commands_that_look_the_same_stay_apart(self):
        report = self.report(plug("P", "a\nb"), plug("P", "a b"))
        self.assertEqual(len(report.kinds), 2)


class TemplateTests(Project):
    def test_a_starting_file_is_written_and_reads_back_with_nothing_declared(self):
        out_file = self.elsewhere / "start.json"
        code, out, err = run("plugins", str(self.data), "--template", str(out_file))
        self.assertEqual(code, 0, err)
        self.assertIn("none declared yet", out)
        effects = pe.parse_plugin_effects(out_file.read_text(encoding="utf-8"))
        self.assertEqual(effects.count(), 0)
        data = json.loads(out_file.read_text(encoding="utf-8"))
        self.assertEqual(sorted(data["plugins"]), ["Pics", "Zoom"])
        self.assertEqual(sorted(data["plugins"]["Pics"]["commands"]), ["erase", "other"])
        self.assertIn("arguments: ZoomValue", data["plugins"]["Zoom"]["commands"]["Zoom"]["note"])

    def test_it_is_refused_inside_the_project_folder(self):
        for target in (self.root / "start.json", self.data / "start.json", self.root / "js" / "start.json"):
            with self.subTest(target=target.name):
                code, _, err = run("plugins", str(self.data), "--template", str(target))
                self.assertEqual(code, 2)
                self.assertIn("inside the project folder", err)
                self.assertFalse(target.exists())

    def test_it_never_overwrites(self):
        out_file = self.elsewhere / "start.json"
        out_file.write_text("mine", encoding="utf-8")
        code, _, err = run("plugins", str(self.data), "--template", str(out_file))
        self.assertEqual(code, 2)
        self.assertIn("never overwrites", err)
        self.assertEqual(out_file.read_text(encoding="utf-8"), "mine")

    def test_the_folder_must_exist(self):
        code, _, err = run("plugins", str(self.data), "--template", str(self.elsewhere / "no" / "start.json"))
        self.assertEqual(code, 2)
        self.assertIn("does not exist", err)

    def test_it_cannot_be_combined_with_one_plugin(self):
        code, _, err = run("plugins", str(self.data), "--template", str(self.elsewhere / "s.json"), "--plugin", "Zoom")
        self.assertEqual(code, 2)
        self.assertIn("leave --plugin out", err)

    def test_unreadable_names_are_left_out(self):
        files = {"Map001.json": game_map([page([cmd(357, []), plug("P", "go"), cmd(0, [])])])}
        data = plugins.template(plugins.plugin_commands(walk_files(files)))
        self.assertEqual(list(data["plugins"]), ["P"])


if __name__ == "__main__":
    unittest.main()
