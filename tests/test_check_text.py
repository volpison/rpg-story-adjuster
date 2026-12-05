import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import printer  # noqa: E402
from rpg_story_adjuster.checktext import TextCheckError, check_file, check_text, find_files  # noqa: E402
from tests import corpus  # noqa: E402
from tests.test_cli import run  # noqa: E402


class CheckTextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.text = self.root / "text"
        self.text.mkdir()
        for name, value in corpus.project_data().items():
            (self.text / (name[:-5] + ".rpgsa")).write_bytes(printer.print_file(name, value).encode("utf-8"))
        self.one = sorted(self.text.glob("*.rpgsa"))[0]

    def test_printed_files_are_fine_and_nothing_changes(self):
        before = {p.name: p.read_bytes() for p in self.text.iterdir()}
        code, out, err = run("check-text", str(self.text))
        self.assertEqual((code, err), (0, ""))
        self.assertIn(": fine (", out)
        self.assertIn(f"All {len(before)} files can be read back. Nothing was changed.", out)
        self.assertEqual({p.name: p.read_bytes() for p in self.text.iterdir()}, before)

    def test_one_file_and_a_folder_can_be_mixed(self):
        report = check_text([str(self.one), str(self.text)])
        self.assertEqual(len(report.results), 1 + len(list(self.text.glob("*.rpgsa"))))
        self.assertTrue(report.ok)

    def test_a_mistake_is_reported_with_file_line_and_column_and_exit_code_1(self):
        text = self.one.read_bytes().decode("utf-8")
        lines = text.split("\n")
        target = next(i for i, line in enumerate(lines) if line.strip().startswith("wait "))
        lines[target] = lines[target].replace("wait ", "pause ")
        self.one.write_bytes("\n".join(lines).encode("utf-8"))
        code, out, err = run("check-text", str(self.text))
        self.assertEqual(code, 1)
        indent = len(lines[target]) - len(lines[target].lstrip())
        self.assertIn(f"{self.one}:{target + 1}:{indent + 1}: this line is not a command the tool knows", out)
        self.assertIn("1 of ", out)
        self.assertIn("fix it and run the command again. Nothing was changed.", out)
        self.assertEqual(sum(": fine (" in line for line in out.splitlines()), len(list(self.text.glob("*.rpgsa"))) - 1)

    def test_a_file_that_is_not_utf8_says_where_and_how_to_save_it(self):
        bad = self.root / "Bad.rpgsa"
        bad.write_bytes("#! rpg-story-text 1\nfile \"Map001.json\"\n  |é caf".encode("utf-8") + b"\xe9|\n")
        result = check_file(bad)
        self.assertIn(f"{bad}:3:9: this is not UTF-8 text. Save the file as UTF-8", result.error)

    def test_a_byte_order_mark_is_explained(self):
        bad = self.root / "Bom.rpgsa"
        bad.write_bytes(b"\xef\xbb\xbf" + self.one.read_bytes())
        self.assertIn("byte order mark", check_file(bad).error)

    def test_a_missing_path_or_an_empty_folder_is_a_usage_error(self):
        code, out, err = run("check-text", str(self.root / "nope"))
        self.assertEqual(code, 2)
        self.assertIn("is not a file or a folder", err)
        empty = self.root / "empty"
        empty.mkdir()
        code, out, err = run("check-text", str(empty))
        self.assertEqual(code, 2)
        self.assertIn("There is no .rpgsa file in", err)
        with self.assertRaises(TextCheckError):
            find_files([str(self.root / "nope")])

    def test_a_folder_that_cannot_be_listed_is_a_usage_error_not_a_traceback(self):
        with mock.patch.object(Path, "iterdir", side_effect=PermissionError(13, "Permission denied")):
            code, out, err = run("check-text", str(self.text))
        self.assertEqual(code, 2)
        self.assertIn("could not be opened (Permission denied)", err)
        self.assertNotIn("Traceback", err)

    def test_numbers_with_thousands_of_digits_are_a_mistake_in_the_file_not_a_crash(self):
        big = "9" * 5000
        head = '#! rpg-story-text 1\nfile "Map001.json"\n'
        cases = {
            "version": f"#! rpg-story-text {big}\n",
            "event": head + f'event {big} "x"\n',
            "page": head + f'event 1 "x"\n  page {big}\n',
            "raw code": head + f'event 1 "x"\n  page 1\n    raw {big} []\n  end page\nend event\nend file\n',
            "json": head + f'event 1 "x"\n  page 1\n    raw 9001 [{big}]\n  end page\nend event\nend file\n',
        }
        good = self.root / "Good.rpgsa"
        good.write_bytes(self.one.read_bytes())
        for name, text in cases.items():
            bad = self.root / "Bad.rpgsa"
            bad.write_bytes(text.encode("utf-8"))
            with self.subTest(name):
                code, out, err = run("check-text", str(bad), str(good))
                self.assertEqual(code, 1, out + err)
                self.assertIn("Bad.rpgsa:", out)
                self.assertIn("Good.rpgsa: fine", out)           # the later file was still checked

    def test_other_files_in_a_folder_are_left_alone(self):
        (self.text / "notes.txt").write_text("not a story text", encoding="utf-8")
        report = check_text([str(self.text)])
        self.assertTrue(report.ok)
        self.assertNotIn("notes.txt", " ".join(r.path for r in report.results))

    def test_the_counts_are_the_lists_and_records_of_the_file(self):
        result = check_file(self.one)
        self.assertGreater(result.lists, 0)
        self.assertGreater(result.commands, result.lists)


if __name__ == "__main__":
    unittest.main()
