import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import printer  # noqa: E402
from rpg_story_adjuster.printout import text_name  # noqa: E402
from tests import corpus  # noqa: E402
from tests.test_cli import run  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "corpus"


def fingerprint(folder: Path) -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).rglob("*")) if p.is_file()}


class PrintCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.data = corpus.write_corpus(self.root / "game" / "data")
        self.out = self.root / "text"
        self.before = fingerprint(self.data)

    def assertProjectUnchanged(self):
        self.assertEqual(fingerprint(self.data), self.before)

    def test_one_file_goes_to_the_console_as_its_text(self):
        code, out, err = run("print", str(self.data), "--file", "Map001.json")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(out, printer.print_file("Map001.json", corpus.project_data()["Map001.json"]))
        self.assertProjectUnchanged()

    def test_the_project_folder_can_be_given_instead_of_its_data_folder(self):
        code, out, _ = run("print", str(self.data.parent), "--file", "CommonEvents.json")
        self.assertEqual(code, 0)
        self.assertTrue(out.startswith("#! rpg-story-text 1\n#! base sha256:"))
        self.assertIn('\nfile "CommonEvents.json"\ncommon event', out)

    def test_one_event_and_one_page(self):
        value = corpus.project_data()["Map001.json"]
        first = next(e for e in value["events"] if e)["id"]
        code, out, _ = run("print", str(self.data), "--file", "Map001.json", "--event", str(first))
        self.assertEqual(code, 0)
        self.assertEqual(out.count("\nevent "), 1)
        self.assertEqual(out, printer.print_file("Map001.json", value, event=first))
        code, page_out, _ = run("print", str(self.data), "--file", "Map001.json", "--event", str(first), "--page", "1")
        self.assertEqual(code, 0)
        self.assertEqual(page_out.count("\n  page "), 1)

    def test_an_event_or_page_that_is_not_there_is_said_plainly(self):
        code, out, err = run("print", str(self.data), "--file", "Map001.json", "--event", "999")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Map001.json has no event 999 with commands.", err)
        code, _, err = run("print", str(self.data), "--file", "Map001.json", "--event", "1", "--page", "99")
        self.assertEqual(code, 2)
        self.assertIn("page 99", err)

    def test_a_file_that_is_not_an_event_file_lists_the_ones_that_are(self):
        code, out, err = run("print", str(self.data), "--file", "Nothing.json")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("Nothing.json is not one of this project's event files.", err)
        self.assertIn("Map001.json", err)

    def test_the_options_that_need_each_other(self):
        for argv, words in ((["--event", "1"], "--file"), (["--page", "1"], "--file"),
                            (["--file", "Map001.json", "--page", "1"], "--event"),
                            (["--file", "Map001.json", "--event", "1", "--out", str(self.out)], "cannot be combined"),
                            ([], "--out FOLDER")):
            with self.subTest(argv=argv):
                code, out, err = run("print", str(self.data), *argv)
                self.assertEqual((code, out), (2, ""))
                self.assertIn(words, err)
        self.assertFalse(self.out.exists())

    def test_a_whole_project_is_written_to_a_folder_as_the_golden_files(self):
        code, out, err = run("print", str(self.data), "--out", str(self.out))
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(sorted(p.name for p in self.out.iterdir()),
                         ["CommonEvents.rpgsa", "Map001.rpgsa", "Troops.rpgsa"])
        for name in ("Map001", "CommonEvents", "Troops"):
            self.assertEqual((self.out / f"{name}.rpgsa").read_bytes(), (GOLDEN / f"{name}.rpgsa").read_bytes())
        self.assertIn("Wrote 3 text files to", out)
        self.assertIn("The project was not changed.", out)
        self.assertIn("written as `raw` lines", out)                 # the corpus has deliberately raw lists
        self.assertProjectUnchanged()

    def test_the_files_are_utf8_with_unix_line_ends(self):
        run("print", str(self.data), "--out", str(self.out))
        for path in self.out.iterdir():
            raw = path.read_bytes()
            raw.decode("utf-8")
            self.assertNotIn(b"\r", raw)

    def test_one_file_can_be_written_and_the_others_are_left_alone(self):
        self.out.mkdir()
        (self.out / "notes.txt").write_text("mine", encoding="utf-8")
        (self.out / "Troops.rpgsa").write_text("old", encoding="utf-8")
        code, out, _ = run("print", str(self.data), "--file", "Map001.json", "--out", str(self.out))
        self.assertEqual(code, 0)
        self.assertIn("Wrote 1 text files", out)
        self.assertEqual((self.out / "notes.txt").read_text(encoding="utf-8"), "mine")
        self.assertEqual((self.out / "Troops.rpgsa").read_text(encoding="utf-8"), "old")
        self.assertTrue((self.out / "Map001.rpgsa").is_file())

    def test_printing_twice_gives_the_same_files(self):
        run("print", str(self.data), "--out", str(self.out))
        first = fingerprint(self.out)
        run("print", str(self.data), "--out", str(self.out))
        self.assertEqual(fingerprint(self.out), first)

    def test_the_folder_must_be_outside_the_data_folder(self):
        for target in (self.data, self.data / "text", self.data / "a" / "b"):
            with self.subTest(target=str(target.relative_to(self.root))):
                code, out, err = run("print", str(self.data), "--out", str(target))
                self.assertEqual((code, out), (2, ""))
                self.assertIn("must not be written inside the game's data folder", err)
        self.assertProjectUnchanged()
        self.assertFalse((self.data / "text").exists())

    def test_a_folder_next_to_data_inside_the_project_is_allowed(self):
        code, _, _ = run("print", str(self.data), "--out", str(self.data.parent / "story-text"))
        self.assertEqual(code, 0)
        self.assertProjectUnchanged()

    def test_a_target_that_is_a_file_is_refused(self):
        self.out.write_text("x", encoding="utf-8")
        code, _, err = run("print", str(self.data), "--out", str(self.out))
        self.assertEqual(code, 2)
        self.assertIn("is a file, not a folder", err)

    def test_a_file_that_is_not_valid_json_is_a_problem_and_the_rest_is_still_written(self):
        (self.data / "Map002.json").write_bytes(b"{not json")
        before = fingerprint(self.data)
        code, out, _ = run("print", str(self.data), "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("Problem: Map002.json is not valid JSON", out)
        self.assertTrue((self.out / "Map001.rpgsa").is_file())
        self.assertFalse((self.out / "Map002.rpgsa").exists())
        self.assertEqual(fingerprint(self.data), before)
        code, _, err = run("print", str(self.data), "--file", "Map002.json")
        self.assertEqual(code, 2)
        self.assertIn("is not valid JSON", err)

    def test_not_a_project_is_said_plainly(self):
        code, out, err = run("print", str(self.root), "--out", str(self.out))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("does not look like an RPG Maker MZ project", err)

    def test_an_empty_out_is_still_an_out(self):
        code, out, err = run("print", str(self.data), "--file", "Map001.json", "--event", "3", "--out", "")
        self.assertEqual((code, out), (2, ""))
        self.assertIn("cannot be combined", err)

    def test_a_page_whose_list_is_not_a_list_is_a_problem_not_silence(self):
        value = corpus.project_data()["Map001.json"]
        ev = next(e for e in value["events"] if e)
        ev["pages"][0]["list"] = "broken"
        corpus.write_corpus(self.data, {"Map001.json": value})
        code, out, err = run("print", str(self.data), "--file", "Map001.json")
        self.assertEqual(code, 1)
        self.assertIn("Problem: Map001.json", err)
        code, out, _ = run("print", str(self.data), "--out", str(self.out))
        self.assertEqual(code, 1)
        self.assertIn("Problem: Map001.json", out)

    def _link(self, link: Path, target: Path):
        try:
            link.symlink_to(target)
        except (OSError, NotImplementedError):
            self.skipTest("this system does not allow symbolic links here")

    def test_a_link_in_the_folder_is_replaced_and_what_it_pointed_to_is_not_written(self):
        self.out.mkdir()
        self._link(self.out / "Map001.rpgsa", self.data / "Map001.json")
        code, _, _ = run("print", str(self.data), "--out", str(self.out))
        self.assertEqual(code, 0)
        self.assertProjectUnchanged()
        self.assertFalse((self.out / "Map001.rpgsa").is_symlink())
        self.assertEqual((self.out / "Map001.rpgsa").read_bytes(), (GOLDEN / "Map001.rpgsa").read_bytes())

    def test_a_hard_link_to_a_data_file_is_not_written_through(self):
        import os
        self.out.mkdir()
        try:
            os.link(self.data / "Map001.json", self.out / "Map001.rpgsa")
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("this system does not allow hard links here")
        code, _, _ = run("print", str(self.data), "--out", str(self.out))
        self.assertEqual(code, 0)
        self.assertProjectUnchanged()
        self.assertEqual((self.out / "Map001.rpgsa").read_bytes(), (GOLDEN / "Map001.rpgsa").read_bytes())

    def test_no_temporary_file_is_left_behind(self):
        run("print", str(self.data), "--out", str(self.out))
        self.assertEqual([p.name for p in self.out.iterdir() if p.name.endswith(".tmp")], [])

    def test_a_link_to_the_data_folder_is_refused_as_the_folder(self):
        link = self.root / "alias"
        self._link(link, self.data)
        code, out, err = run("print", str(self.data), "--out", str(link))
        self.assertEqual((code, out), (2, ""))
        self.assertIn("must not be written inside the game's data folder", err)
        self.assertProjectUnchanged()
        code, _, err = run("print", str(self.data), "--out", str(link / "deeper"))
        self.assertEqual(code, 2)
        self.assertProjectUnchanged()

    def test_the_text_name(self):
        self.assertEqual(text_name("Map014.json"), "Map014.rpgsa")
        self.assertEqual(text_name("CommonEvents.JSON"), "CommonEvents.rpgsa")


if __name__ == "__main__":
    unittest.main()
