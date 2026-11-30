import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.project import (ProjectError, data_folder, event_file_names, load_files,  # noqa: E402
                                         read_snapshot, walk_project)
from tests.fixtures import project_data, write_project  # noqa: E402


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_the_data_folder_may_be_given_directly_or_through_the_project_folder(self):
        write_project(self.root / "game" / "data")
        self.assertEqual(data_folder(self.root / "game"), self.root / "game" / "data")
        self.assertEqual(data_folder(self.root / "game" / "data"), self.root / "game" / "data")

    def test_a_folder_that_is_not_a_project_says_what_to_do(self):
        (self.root / "empty").mkdir()
        with self.assertRaisesRegex(ProjectError, "does not look like an RPG Maker MZ project.*Choose the folder"):
            data_folder(self.root / "empty")
        with self.assertRaises(ProjectError):
            data_folder(self.root / "missing")

    def test_event_files_only_and_in_order(self):
        folder = write_project(self.root / "data")
        for name in ("Map010.json", "Map002.json", "Actors.json", "MapInfos.json", "Map001.json.bak"):
            (folder / name).write_bytes(b"[]")
        self.assertEqual(event_file_names(folder),
                         ["CommonEvents.json", "Map001.json", "Map002.json", "Map010.json", "Troops.json"])

    def test_the_enemies_file_is_read_for_its_action_conditions(self):
        folder = write_project(self.root / "data")
        (folder / "Enemies.json").write_bytes(b'[null,{"id":1,"name":"Bat","actions":'
                                             b'[{"conditionType":6,"conditionParam1":12}]}]')
        self.assertIn("Enemies.json", event_file_names(folder))
        self.assertEqual([s.number for s in walk_project(folder).slots], [12, 28])

    def test_walk_project_reads_all_the_event_files(self):
        folder = write_project(self.root / "data")
        w = walk_project(folder)
        self.assertEqual(len(w.lists), 9)
        self.assertEqual(w.problems, ())

    def test_accents_survive_and_a_byte_order_mark_is_accepted(self):
        data = project_data()
        data["Map001.json"]["events"][1]["name"] = "Aubergiste é"
        folder = write_project(self.root / "data", data)
        raw = (folder / "Map001.json").read_bytes()
        (folder / "Map001.json").write_bytes(b"\xef\xbb\xbf" + raw)
        w = walk_project(folder)
        self.assertIn("event 1 (Aubergiste é)", w.lists[1].label)

    def test_a_file_that_is_not_json_is_reported_and_the_rest_is_read(self):
        folder = write_project(self.root / "data")
        (folder / "Map002.json").write_bytes(b'{"events": [')
        (folder / "Map003.json").write_bytes(b"\xff\xfe")
        files, problems = load_files(folder)
        self.assertEqual(sorted(files), ["CommonEvents.json", "Map001.json", "Troops.json"])
        self.assertEqual([p.file for p in problems], ["Map002.json", "Map003.json"])
        self.assertTrue(all("so it was not read" in str(p) for p in problems))
        w = walk_project(folder)
        self.assertEqual(len(w.lists), 9)
        self.assertEqual(len(w.problems), 2)

    def test_nothing_is_written(self):
        folder = write_project(self.root / "data")
        before = {p.name: p.read_bytes() for p in folder.iterdir()}
        walk_project(folder)
        self.assertEqual({p.name: p.read_bytes() for p in folder.iterdir()}, before)


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)

    def test_signatures_are_checksums_of_the_bytes_that_were_read(self):
        import hashlib
        folder = write_project(self.root / "data")
        snap = read_snapshot(folder)
        self.assertEqual(sorted(snap.signatures), ["CommonEvents.json", "Map001.json", "Troops.json"])
        self.assertEqual(snap.signatures["Map001.json"], hashlib.sha256((folder / "Map001.json").read_bytes()).hexdigest())

    def test_limits_come_from_system_json_and_are_empty_when_it_does_not_say(self):
        folder = write_project(self.root / "data")
        self.assertEqual(read_snapshot(folder).limits, {})
        (folder / "System.json").write_bytes(b'{"switches":[null,"a","b"],"variables":[null,"x","y","z"]}')
        self.assertEqual(read_snapshot(folder).limits, {"switch": 2, "variable": 3})
        (folder / "System.json").write_bytes(b"not json")
        self.assertEqual(read_snapshot(folder).limits, {})


if __name__ == "__main__":
    unittest.main()
