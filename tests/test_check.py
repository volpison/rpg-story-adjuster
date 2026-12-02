import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import blocks  # noqa: E402
from rpg_story_adjuster.check import GATES, R1, R2, R2B, SHAPES, check_project  # noqa: E402
from tests import corpus  # noqa: E402
from tests.test_cli import run  # noqa: E402


class CorpusTests(unittest.TestCase):
    """The gates of docs/technical/pipeline.md on the committed corpus: this is what CI proves on every change."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.folder = corpus.write_corpus(Path(cls.tmp.name) / "data")
        cls.report = check_project(cls.folder)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_gate_passes(self):
        self.assertEqual([(f.gate, f.where, f.detail) for f in self.report.failures], [])
        self.assertEqual(self.report.problems, ())
        self.assertTrue(self.report.ok)
        for gate in GATES:
            self.assertEqual(self.report.failed(gate), 0, gate)

    def test_the_corpus_is_what_it_says(self):
        self.assertEqual(self.report.files, 3)
        self.assertEqual(self.report.command_lists, len(corpus.GOOD_LISTS) + len(corpus.RAW_LISTS) + 2 + 2)
        self.assertGreater(self.report.route_lists, 0)

    def test_exactly_the_lists_meant_to_be_raw_are_raw(self):
        first_raw = len(corpus.GOOD_LISTS) + 1
        expected = [f"Map001.json · event {i} (EV{i:03}) · page 1"
                    for i in range(first_raw, first_raw + len(corpus.RAW_LISTS))]
        self.assertEqual(list(self.report.raw_lists), expected)

    def test_commands_the_table_does_not_know_are_counted(self):
        self.assertEqual(self.report.raw_commands, {9001: 1, 9002: 1, 9100: 1, 9101: 1})

    def test_every_block_shape_of_the_rules_is_in_the_corpus(self):
        self.assertEqual(self.report.not_seen, ())
        self.assertEqual(set(self.report.seen), set(SHAPES))

    def test_each_raw_list_comes_back_exactly_and_each_good_one_is_not_raw(self):
        for name, commands in {**corpus.GOOD_LISTS, **corpus.RAW_LISTS}.items():
            with self.subTest(name):
                from rpg_story_adjuster.model import Record
                records = [Record(d["code"], d["indent"], d.get("parameters"), i, (i,),
                                  tuple((k, v) for k, v in d.items() if k not in ("code", "indent", "parameters")), d)
                           for i, d in enumerate(commands)]
                lifted = blocks.lift(records)
                self.assertEqual(lifted.raw, name in corpus.RAW_LISTS)
                self.assertEqual(blocks.lower(lifted), commands)

    def test_the_corpus_is_in_mzs_compact_layout_so_r1_holds_by_bytes(self):
        raw = (self.folder / "Map001.json").read_bytes()
        self.assertEqual(raw, json.dumps(json.loads(raw.decode("utf-8")), separators=(",", ":"),
                                         ensure_ascii=False).encode("utf-8"))


class GateSensitivityTests(unittest.TestCase):
    """A gate that cannot fail proves nothing: each of these breaks something and expects the gate to say so."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name) / "data"

    def check_with(self, change):
        data = corpus.project_data()
        change(data)
        corpus.write_corpus(self.folder, data)
        return check_project(self.folder)

    def test_a_file_in_another_layout_fails_r1_only(self):
        corpus.write_corpus(self.folder)
        value = json.loads((self.folder / "Map001.json").read_text(encoding="utf-8"))
        (self.folder / "Map001.json").write_text(json.dumps(value, indent=1), encoding="utf-8")
        report = check_project(self.folder)
        self.assertGreater(report.failed(R1), 0)
        self.assertEqual((report.failed(R2), report.failed(R2B)), (0, 0))
        self.assertFalse(report.ok)

    def test_a_command_the_reader_skips_fails_r2(self):
        def change(data):
            data["Map001.json"]["events"][1]["pages"][0]["list"].insert(0, {"code": 121, "parameters": [1, 1, 0]})
        report = self.check_with(change)
        self.assertEqual(report.failed(R2), 1)
        self.assertIn("skipped", report.failures[0].detail)
        self.assertTrue(report.problems)                                # the walker said so too

    def test_a_lower_that_drops_a_key_fails_r2(self):
        real = blocks.lower

        def lossy(lifted):
            return [{k: v for k, v in record.items() if k != "collapsed"} for record in real(lifted)]
        corpus.write_corpus(self.folder)
        with mock.patch("rpg_story_adjuster.check.blocks.lower", lossy):
            report = check_project(self.folder)
        self.assertGreater(report.failed(R2), 0)                        # the bug the second game exposed
        self.assertTrue(any("do not give back" in f.detail for f in report.failures))

    def test_a_patch_that_changes_a_byte_fails_r2b(self):
        corpus.write_corpus(self.folder)
        with mock.patch("rpg_story_adjuster.check.patch_lists", lambda raw, patches: raw + b" "):
            report = check_project(self.folder)
        self.assertEqual(report.failed(R2B), 3)                         # one per file
        self.assertEqual(report.failed(R2), 0)

    def test_files_that_cannot_be_read_are_problems_not_crashes(self):
        corpus.write_corpus(self.folder)
        (self.folder / "Map002.json").write_bytes(b"{not json")
        (self.folder / "Map003.json").write_bytes(b'{"events":[],"events":[]}')           # a key twice
        report = check_project(self.folder)
        self.assertEqual(sorted(p.file for p in report.problems), ["Map002.json", "Map003.json"])
        self.assertFalse(report.ok)
        self.assertEqual(report.files, 3)

    def test_a_project_without_event_files_checks_nothing_and_passes(self):
        self.folder.mkdir(parents=True)
        (self.folder / "System.json").write_bytes(b"{}")
        report = check_project(self.folder)
        self.assertEqual((report.files, report.command_lists, report.ok), (0, 0, True))


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = corpus.write_corpus(Path(self.tmp.name) / "data")

    def test_a_passing_project(self):
        before = {p.name: p.read_bytes() for p in self.folder.iterdir()}
        code, out, err = run("check", str(self.folder))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Nothing was changed.", out)
        self.assertIn("R1: pass", out)
        self.assertIn("R2: pass", out)
        self.assertIn("R2b: pass", out)
        self.assertIn("Not understood, but kept exactly: 8 lists", out)
        self.assertIn("All gates pass.", out)
        self.assertNotIn("Not in this project", out)
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.iterdir()}, before)

    def test_the_project_folder_or_its_data_folder(self):
        code, out, _ = run("check", str(self.folder.parent))
        self.assertEqual(code, 0)

    def test_a_failing_project_says_what_and_exits_1(self):
        value = json.loads((self.folder / "Map001.json").read_text(encoding="utf-8"))
        (self.folder / "Map001.json").write_text(json.dumps(value, indent=1), encoding="utf-8")
        code, out, _ = run("check", str(self.folder))
        self.assertEqual(code, 1)
        self.assertIn("R1:", out)
        self.assertIn("FAILED", out)
        self.assertIn("Map001.json · event 1", out)
        self.assertRegex(out, r"\.\.\. and \d+ more")                 # the list of failures is cut after ten
        self.assertIn("Some gates failed.", out)

    def test_shapes_that_were_not_in_the_project_are_listed(self):
        folder = Path(self.tmp.name) / "small"
        from tests.fixtures import write_project
        write_project(folder)
        code, out, _ = run("check", str(folder))
        self.assertEqual(code, 0)
        self.assertIn("Not in this project, so not exercised:", out)
        self.assertIn("Loop", out.split("Not in this project, so not exercised:")[1])

    def test_not_a_project(self):
        code, out, err = run("check", str(Path(self.tmp.name) / "nothing"))
        self.assertEqual(code, 2)
        self.assertIn("does not look like", err)


if __name__ == "__main__":
    unittest.main()
