import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.project import (ProjectError, data_folder, event_file_names, load_files,  # noqa: E402
                                         parse_json, read_parts, read_snapshot, system_names, walk_project, map_names, MapName)
from tests.fixtures import project_data, write_project  # noqa: E402


def _reference_has_non_finite(value):
    """The check the window used to make on the finished value (kept here to compare against)."""
    stack = [value]
    while stack:
        v = stack.pop()
        if isinstance(v, float):
            if v != v or v in (float("inf"), float("-inf")):
                return True
        elif isinstance(v, dict):
            stack.extend(v.values())
        elif isinstance(v, list):
            stack.extend(v)
    return False


class ParseJsonTests(unittest.TestCase):
    def test_numbers_json_cannot_write_are_noticed_while_reading(self):
        for text, expected in [("[1, 2.5, -3e2, 1E5, 0.0]", False), ('{"a": [{"b": 1e400}]}', True),
                               ('{"a": -1e400}', True), ("[NaN]", True), ("[Infinity]", True),
                               ("[-Infinity]", True), ('["1e400", "NaN"]', False), ("[1e-400]", False),
                               ("[]", False), ("7", False),
                               ('{"u": 1e400, "u": 0}', False), ('{"u": 0, "u": 1e400}', True),
                               ('{"u": {"a": [NaN]}, "u": 1}', False), ('{"u": 1, "u": {"a": [NaN]}}', True)]:
            with self.subTest(text=text):
                value, flag = parse_json(text)
                self.assertEqual(flag, expected)
                self.assertEqual(flag, _reference_has_non_finite(value))

    def test_ordinary_numbers_read_as_before(self):
        text = '{"a": [1, 2.5, 1e2, true, null, "x"], "b": {"c": -0.25}}'
        import json
        self.assertEqual(parse_json(text)[0], json.loads(text))
        self.assertIsInstance(parse_json("[1e2]")[0][0], float)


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
        self.assertEqual(sorted(snap.signatures), ["CommonEvents.json", "Map001.json", "System.json", "Troops.json"])
        self.assertEqual(snap.signatures["Map001.json"], hashlib.sha256((folder / "Map001.json").read_bytes()).hexdigest())

    def test_a_changed_system_json_changes_the_signatures_because_the_limits_come_from_it(self):
        folder = write_project(self.root / "data")
        before = read_snapshot(folder).signatures
        (folder / "System.json").write_bytes(b'{"switches":[null,"a"]}')
        after = read_snapshot(folder).signatures
        self.assertNotEqual(before["System.json"], after["System.json"])
        self.assertEqual({k: v for k, v in before.items() if k != "System.json"},
                         {k: v for k, v in after.items() if k != "System.json"})

    def test_a_read_that_reuses_parts_equals_a_fresh_read_and_parses_only_what_changed(self):
        from unittest import mock
        from rpg_story_adjuster import project
        folder = write_project(self.root / "data")
        first = read_snapshot(folder, keep=True)
        path = folder / "Map001.json"
        path.write_bytes(path.read_bytes() + b" ")                      # same data, other bytes
        parsed = []
        real = project.walk_file
        def counting(name, data, *a, **k):
            parsed.append(name)
            return real(name, data, *a, **k)
        with mock.patch.object(project, "walk_file", counting):
            again = read_snapshot(folder, first.parts, keep=True)
        fresh = read_snapshot(folder, keep=True)
        self.assertEqual(parsed, ["Map001.json"])
        self.assertEqual(again, fresh)
        self.assertNotEqual(again.signatures["Map001.json"], first.signatures["Map001.json"])
        self.assertEqual(again.signatures["Troops.json"], first.signatures["Troops.json"])

    def test_a_file_holding_null_is_kept_and_the_walker_says_it_is_not_a_map(self):
        folder = write_project(self.root / "data")
        (folder / "Map002.json").write_bytes(b"null")
        files, problems = load_files(folder)
        self.assertIn("Map002.json", files)
        self.assertIsNone(files["Map002.json"])
        self.assertEqual(problems, [])
        self.assertEqual([p.file for p in walk_project(folder).problems], ["Map002.json"])
        self.assertIn("not a map", walk_project(folder).problems[0].message)

    def test_load_files_does_not_walk(self):
        from unittest import mock
        from rpg_story_adjuster import project
        folder = write_project(self.root / "data")
        with mock.patch.object(project, "walk_file", side_effect=AssertionError("walked")):
            load_files(folder)

    def test_parts_kept_without_data_are_not_reused_when_data_is_wanted(self):
        folder = write_project(self.root / "data")
        light = read_parts(folder)
        full = read_parts(folder, light, keep=True)
        self.assertTrue(all(part.data is not None for part in full.values()))

    def test_a_file_that_is_not_json_has_a_problem_and_a_signature_of_its_bytes(self):
        import hashlib
        folder = write_project(self.root / "data")
        (folder / "Map002.json").write_bytes(b"{not json")
        snap = read_snapshot(folder)
        self.assertEqual(snap.signatures["Map002.json"], hashlib.sha256(b"{not json").hexdigest())
        self.assertEqual([p.file for p in snap.walk.problems], ["Map002.json"])

    def test_a_missing_system_json_is_not_an_error_for_the_snapshot(self):
        folder = write_project(self.root / "data")
        (folder / "System.json").unlink()
        # data_folder needs System.json to recognise a project, so this is a ProjectError, not a crash
        with self.assertRaises(ProjectError):
            read_snapshot(folder)

    def test_limits_come_from_system_json_and_are_empty_when_it_does_not_say(self):
        folder = write_project(self.root / "data")
        self.assertEqual(read_snapshot(folder).limits, {})
        (folder / "System.json").write_bytes(b'{"switches":[null,"a","b"],"variables":[null,"x","y","z"]}')
        self.assertEqual(read_snapshot(folder).limits, {"switch": 2, "variable": 3})
        (folder / "System.json").write_bytes(b"not json")
        self.assertEqual(read_snapshot(folder).limits, {})

    def test_names_are_the_named_entries_only_and_never_crash(self):
        folder = write_project(self.root / "data")
        empty = {"switch": {}, "variable": {}}
        self.assertEqual(system_names(folder), empty)
        (folder / "System.json").write_bytes('{"switches":[null,"Door"," ",7,"Caf\u00e9"],"variables":[null,"Gold"]}'.encode("utf-8"))
        self.assertEqual(system_names(folder), {"switch": {1: "Door", 4: "Caf\u00e9"}, "variable": {1: "Gold"}})
        (folder / "System.json").write_bytes(b'{"switches":"x","variables":[]}')
        self.assertEqual(system_names(folder), empty)
        (folder / "System.json").write_bytes(b"not json")
        self.assertEqual(system_names(folder), empty)
        (folder / "System.json").write_bytes(b"[1]")
        self.assertEqual(system_names(folder), empty)
        (folder / "System.json").unlink()
        self.assertEqual(system_names(folder), empty)


class MapNamesTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.folder = Path(self._tmp.name)

    def write(self, content):
        raw = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
        (self.folder / "MapInfos.json").write_bytes(raw)

    def test_the_names_and_the_path_down_from_the_top_map(self):
        self.write([None,
                    {"id": 19, "expanded": True, "name": "Campus", "order": 5, "parentId": 0, "scrollX": 1, "scrollY": 2},
                    {"id": 28, "expanded": True, "name": "Campus_Night", "order": 149, "parentId": 19, "scrollX": 832,
                     "scrollY": 624},
                    {"id": 30, "name": "Room", "order": 150, "parentId": 28}])
        maps = map_names(self.folder)
        self.assertEqual(sorted(maps), ["Map019.json", "Map028.json", "Map030.json"])
        self.assertEqual(maps["Map028.json"], MapName("Campus_Night", ("Campus", "Campus_Night"), 19, 149))
        self.assertEqual(maps["Map019.json"].path, ("Campus",))
        self.assertEqual(maps["Map030.json"].path, ("Campus", "Campus_Night", "Room"))

    def test_a_file_that_is_missing_or_cannot_be_read_gives_nothing(self):
        self.assertEqual(map_names(self.folder), {})
        for bad in (b"not json", b"{}", b'"text"', b"[", b"[" * 100000):
            self.write(bad)
            self.assertEqual(map_names(self.folder), {}, bad[:10])

    def test_entries_that_are_not_maps_are_left_out(self):
        self.write([None, 3, "x", {"name": "no id"}, {"id": "7", "name": "text id"}, {"id": 0, "name": "zero"},
                    {"id": True, "name": "bool"}, {"id": -2, "name": "negative"}, {"id": 4, "name": "Fine"}])
        self.assertEqual(list(map_names(self.folder)), ["Map004.json"])

    def test_a_missing_parent_or_a_loop_ends_the_path_there(self):
        self.write([None, {"id": 1, "name": "A", "parentId": 99}, {"id": 2, "name": "B", "parentId": 3},
                    {"id": 3, "name": "C", "parentId": 2}, {"id": 4, "name": "Self", "parentId": 4}])
        maps = map_names(self.folder)
        self.assertEqual(maps["Map001.json"].path, ("A",))
        self.assertEqual(maps["Map002.json"].path, ("C", "B"))
        self.assertEqual(maps["Map003.json"].path, ("B", "C"))
        self.assertEqual(maps["Map004.json"].path, ("Self",))

    def test_odd_values_do_not_break_it(self):
        self.write([None, {"id": 1, "name": 5, "parentId": "x", "order": None}, {"id": 2, "name": "  Spaced  ", "parentId": 1},
                    {"id": 3, "name": ""}])
        maps = map_names(self.folder)
        self.assertEqual(maps["Map001.json"], MapName("", ("Map001",), 0, 0))     # no usable name: the file's own
        self.assertEqual(maps["Map002.json"].path, ("Map001", "Spaced"))
        self.assertEqual(maps["Map003.json"].name, "")

    def test_a_byte_order_mark_and_accents_are_accepted(self):
        self.write(b"\xef\xbb\xbf" + json.dumps([None, {"id": 1, "name": "Café é"}], ensure_ascii=False).encode("utf-8"))
        self.assertEqual(map_names(self.folder)["Map001.json"].name, "Café é")


if __name__ == "__main__":
    unittest.main()
