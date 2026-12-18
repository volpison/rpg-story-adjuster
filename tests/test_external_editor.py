import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.project import ProjectError  # noqa: E402
from rpg_story_window import external_editor as ee  # noqa: E402
from rpg_story_window import settings  # noqa: E402


class ScratchNameTests(unittest.TestCase):
    def test_title_becomes_a_safe_file_name(self):
        self.assertEqual(ee.scratch_name("Map020.json · event 3 (EV003) · page 1"), "Map020-event-3-EV003-page-1.rpgsa")

    def test_empty_title_still_gives_a_name(self):
        self.assertEqual(ee.scratch_name("···"), "page.rpgsa")


class EditorProblemTests(unittest.TestCase):
    def test_problems_are_sentences(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "editor.exe"
            program.write_text("x", encoding="utf-8")
            script = Path(tmp) / "code.cmd"
            script.write_text("x", encoding="utf-8")
            self.assertEqual(ee.editor_problem(str(program)), "")
            self.assertIn("does not exist", ee.editor_problem(str(Path(tmp) / "none.exe")))
            self.assertIn("script", ee.editor_problem(str(script)))
            self.assertIn("No editor", ee.editor_problem(" "))

    def test_command_has_no_shell(self):
        self.assertEqual(ee.command("a b.exe", Path("x y.rpgsa")), ["a b.exe", "x y.rpgsa"])


class KnownEditorsTests(unittest.TestCase):
    def test_finds_installed_programs_in_their_usual_places(self):
        present = {r"C:\Users\a\AppData\Local\Programs\Microsoft VS Code\Code.exe",
                   r"C:\Windows\System32\notepad.exe"}
        env = {"LOCALAPPDATA": r"C:\Users\a\AppData\Local", "SystemRoot": r"C:\Windows"}
        from pathlib import PureWindowsPath
        wanted = {PureWindowsPath(p) for p in present}
        found = ee.known_editors(env, which=lambda name: None, is_file=lambda p: PureWindowsPath(str(p)) in wanted)
        self.assertEqual([name for name, _ in found], ["Visual Studio Code", "Notepad"])

    def test_the_code_script_leads_to_the_program_one_folder_up(self):
        with tempfile.TemporaryDirectory() as tmp:
            program = Path(tmp) / "Code.exe"
            program.write_text("x", encoding="utf-8")
            (Path(tmp) / "bin").mkdir()
            script = Path(tmp) / "bin" / "code.cmd"
            script.write_text("x", encoding="utf-8")
            found = ee.known_editors({}, which=lambda name: str(script) if name == "code" else None)
        self.assertEqual(found, [("Visual Studio Code", str(program))])

    def test_nothing_found_is_an_empty_list(self):
        self.assertEqual(ee.known_editors({}, which=lambda name: None, is_file=lambda p: False), [])


class ReadTextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / "t.rpgsa"

    def test_bom_and_line_ends(self):
        self.path.write_bytes(b"\xef\xbb\xbfa\r\nb\rc\n")
        self.assertEqual(ee.read_text(self.path), "a\nb\nc\n")

    def test_not_utf8_is_a_sentence(self):
        self.path.write_bytes("é".encode("cp1252"))
        with self.assertRaises(ProjectError) as caught:
            ee.read_text(self.path)
        self.assertIn("UTF-8", str(caught.exception))


class SessionTests(unittest.TestCase):
    def test_start_poll_close(self):
        session = ee.Session.start("Map001.json · page 1", "one\n")
        self.addCleanup(session.close)
        self.assertEqual(session.path.read_text(encoding="utf-8"), "one\n")
        self.assertIsNone(session.poll())                        # nothing saved yet
        session.path.write_text("one\n", encoding="utf-8")       # saved, but the same text
        self.assertIsNone(session.poll())
        session.path.write_text("two two\r\n", encoding="utf-8", newline="")
        self.assertEqual(session.poll(), "two two\n")
        self.assertIsNone(session.poll())                        # reported once
        folder = session.folder
        session.close()
        self.assertFalse(folder.exists())

    def test_check_runs_first_and_stops_everything(self):
        def refuse():
            raise ProjectError("no")
        before = set(Path(tempfile.gettempdir()).glob("rpgsa-*"))
        with self.assertRaises(ProjectError):
            ee.Session.start("x", "t", refuse_temp_inside=refuse)
        self.assertEqual(set(Path(tempfile.gettempdir()).glob("rpgsa-*")), before)

    def test_unreadable_text_is_reported_and_next_save_is_looked_at(self):
        session = ee.Session.start("x", "a")
        self.addCleanup(session.close)
        session.path.write_bytes(b"\xff\xfe")
        with self.assertRaises(ProjectError):
            session.poll()
        session.path.write_text("fixed!", encoding="utf-8")
        self.assertEqual(session.poll(), "fixed!")


class MultiSessionTests(unittest.TestCase):
    def test_names_that_shorten_alike_get_their_own_files(self):
        session = ee.MultiSession.start({"Map\u0661.json": "one\n", "Map\u0662.json": "two\n"})
        self.addCleanup(session.close)
        self.assertEqual(len({p.name for p in session.paths}), 2)
        self.assertEqual([p.read_text(encoding="utf-8") for p in session.paths], ["one\n", "two\n"])
        session.sessions["Map\u0662.json"].path.write_text("two!\n", encoding="utf-8", newline="")
        self.assertEqual(session.poll(), ({"Map\u0662.json": "two!\n"}, ""))

    def test_every_unreadable_file_is_named(self):
        session = ee.MultiSession.start({"Map001.json": "a\n", "Map002.json": "b\n", "Map003.json": "c\n"})
        self.addCleanup(session.close)
        for name in ("Map001.json", "Map003.json"):
            session.sessions[name].path.write_bytes(b"\xff\xfe")
        changed, problem = session.poll(final=True)
        self.assertEqual(changed, {})
        self.assertIn("Map001.rpgsa", problem)
        self.assertIn("Map003.rpgsa", problem)
        self.assertNotIn("Map002", problem)

    def test_each_file_has_its_scratch_file_and_a_save_is_reported_once(self):
        session = ee.MultiSession.start({"Map001.json": "a\n", "Troops.json": "t\n"})
        self.addCleanup(session.close)
        self.assertEqual([p.name for p in session.paths], ["Map001.rpgsa", "Troops.rpgsa"])
        self.assertEqual({p.parent for p in session.paths}, {session.folder})
        self.assertEqual(session.poll(), ({}, ""))
        session.sessions["Troops.json"].path.write_text("t2\r\n", encoding="utf-8", newline="")
        self.assertEqual(session.poll(), ({"Troops.json": "t2\n"}, ""))
        self.assertEqual(session.poll(), ({}, ""))
        session.close()
        self.assertFalse(session.folder.exists())

    def test_a_bad_file_is_named_and_does_not_hide_the_good_one(self):
        session = ee.MultiSession.start({"Map001.json": "a", "Troops.json": "t"})
        self.addCleanup(session.close)
        session.sessions["Map001.json"].path.write_bytes(b"\xff\xfe")
        session.sessions["Troops.json"].path.write_text("t2", encoding="utf-8")
        changed, problem = session.poll()
        self.assertEqual(changed, {"Troops.json": "t2"})
        self.assertTrue(problem.startswith("Map001.rpgsa: "), problem)
        session.sessions["Map001.json"].path.write_text("fixed", encoding="utf-8")
        self.assertEqual(session.poll(), ({"Map001.json": "fixed"}, ""))

    def test_the_check_runs_first_and_a_failed_write_leaves_no_folder(self):
        from unittest import mock

        def refuse():
            raise ProjectError("no")
        before = set(Path(tempfile.gettempdir()).glob("rpgsa-*"))
        with self.assertRaises(ProjectError):
            ee.MultiSession.start({"a.json": "t"}, refuse_temp_inside=refuse)
        with mock.patch.object(Path, "write_text", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(ProjectError) as raised:
                ee.MultiSession.start({"a.json": "t", "b.json": "u"})
        self.assertIn("No space left on device", str(raised.exception))
        self.assertEqual(set(Path(tempfile.gettempdir()).glob("rpgsa-*")), before)

    def test_the_program_is_started_with_every_file(self):
        self.assertEqual(ee.command("code.exe", Path("a.rpgsa"), Path("b.rpgsa")), ["code.exe", "a.rpgsa", "b.rpgsa"])


class StampTests(unittest.TestCase):
    def test_unreadable_save_is_looked_at_again(self):
        session = ee.Session.start("x", "a")
        self.addCleanup(session.close)
        session.path.write_text("bbb", encoding="utf-8")        # another size: Windows clocks can be coarse
        real = ee.read_text
        ee.read_text = lambda path: (_ for _ in ()).throw(PermissionError("busy"))
        try:
            self.assertIsNone(session.poll())
        finally:
            ee.read_text = real
        self.assertEqual(session.poll(), "bbb")                  # same stat, but the save was not taken yet

    def test_final_poll_reads_even_when_time_and_size_look_unchanged(self):
        session = ee.Session.start("x", "10")
        self.addCleanup(session.close)
        session.path.write_text("11", encoding="utf-8")
        session._stamp = session._stat()                          # as on a clock too coarse to see the save
        self.assertIsNone(session.poll())
        self.assertEqual(session.poll(final=True), "11")

    def test_failed_write_leaves_no_folder(self):
        before = set(Path(tempfile.gettempdir()).glob("rpgsa-*"))
        real = Path.write_text

        def broken(self, *a, **k):
            raise OSError("disk full")
        Path.write_text = broken
        try:
            with self.assertRaises(ProjectError):
                ee.Session.start("x", "a")
        finally:
            Path.write_text = real
        self.assertEqual(set(Path(tempfile.gettempdir()).glob("rpgsa-*")), before)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "sub"
        self.file = self.folder / "window.json"
        old = os.environ.get("RPGSA_CONFIG")
        os.environ["RPGSA_CONFIG"] = str(self.folder)
        self.addCleanup(lambda: os.environ.pop("RPGSA_CONFIG") if old is None else os.environ.update(RPGSA_CONFIG=old))

    def test_put_get_remove(self):
        self.assertEqual(settings.get("a", "none"), "none")
        self.assertTrue(settings.put("a", "x"))
        self.assertEqual(settings.get("a"), "x")
        self.assertTrue(settings.put("a", None))
        self.assertIsNone(settings.get("a"))

    def test_damaged_file_is_no_settings(self):
        self.file.parent.mkdir(parents=True)
        self.file.write_text("{oops", encoding="utf-8")
        self.assertEqual(settings.load(), {})
        self.assertTrue(settings.put("a", 1))
        self.assertEqual(settings.get("a"), 1)

    def test_file_is_versioned_and_keeps_unknown_keys(self):
        self.folder.mkdir(parents=True)
        self.file.write_text('{"file_type": "rpg-story-adjuster-window-settings", "schema_version": 1, '
                             '"min_reader_version": 1, "later_key": [1]}', encoding="utf-8")
        self.assertTrue(settings.put("a", "x"))
        written = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual((written["schema_version"], written["min_reader_version"], written["later_key"], written["a"]),
                         (1, 1, [1], "x"))
        self.assertEqual(sorted(settings.load()), ["a", "later_key"])
        self.assertEqual([p.name for p in self.folder.iterdir()], ["window.json"])     # no temporary file left

    def test_newer_file_is_refused_and_left_alone(self):
        self.folder.mkdir(parents=True)
        newer = '{"file_type": "rpg-story-adjuster-window-settings", "schema_version": 9, "min_reader_version": 9, "a": 1}'
        self.file.write_text(newer, encoding="utf-8")
        self.assertEqual(settings.load(), {})
        self.assertFalse(settings.put("a", 2))
        self.assertEqual(self.file.read_text(encoding="utf-8"), newer)

    def test_refusal_says_what_to_do(self):
        self.assertEqual(settings.refusal(), "")
        self.folder.mkdir(parents=True)
        self.file.write_text('{"min_reader_version": 5}', encoding="utf-8")
        self.assertIn("newer version", settings.refusal())

    def test_unwritable_place_is_false_not_a_crash(self):
        blocker = Path(self.tmp.name) / "blocker"
        blocker.write_text("x", encoding="utf-8")
        os.environ["RPGSA_CONFIG"] = str(blocker / "inner")
        self.assertFalse(settings.put("a", 1))


if __name__ == "__main__":
    unittest.main()
