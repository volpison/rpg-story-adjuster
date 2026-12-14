"""The per-list index of the scanner against the reader that looks at every command for one ID (a frozen copy in
tests/reference_scan.py): same hits, in the same order, for every ID of both kinds, on the corpus and on many
randomly changed copies of it."""
import copy
import random
import unittest

from rpg_story_adjuster import scan as scan_module
from rpg_story_adjuster import walker
from rpg_story_adjuster.scan import SWITCH, VARIABLE, scan
from tests import reference_scan
from tests.corpus import c, project_data, text

IDS = range(1, 12)
SPREAD = 8
ROUTE_WITH_IDS = {"list": [{"code": 27, "parameters": [3]}, {"code": 28, "parameters": [4]},
                           {"code": 45, "parameters": ["$gameSwitches.setValue(5, true); $gameVariables.value(n)"]},
                           {"code": 99, "parameters": []}, {"code": 0}],
                  "repeat": False, "skippable": False, "wait": True}


def with_ids(data: dict) -> dict:
    """The corpus plus lists that hold every way of naming an ID this scanner reads."""
    data = copy.deepcopy(data)
    commands = (text(0, "Gold \\V[2] and \\V[x] and \\\\V[3]")
                + [c(121, 0, [3, 6, 0]), c(121, 0, [4, 4, 1]), c(121, 0, [9, 2, 1]),
                   c(122, 0, [2, 5, 0, 0, 1]), c(122, 0, [7, 7, 0, 0, 1]),
                   c(111, 0, [1, 4, 0]), c(111, 0, [0, 5, 1]), c(111, 0, [1, 6, 1, 2, 0]),
                   c(355, 0, ["$gameSwitches.setValue(3, true);"]),
                   c(655, 0, ["if ($gameVariables.value(4) > $gameVariables.value(k)) {"]),
                   c(655, 0, ["  $gameSwitches.value(5); // $gameSwitches.value(6)"]),
                   c(205, 0, [-1, ROUTE_WITH_IDS]), c(505, 0, [ROUTE_WITH_IDS["list"][0]]),
                   c(357, 0, ["Plugin", "Cmd", "Label", {"a": "1"}]), c(9999, 0, [1]),
                   c(0, 0)])
    page = {"conditions": {"switch1Valid": True, "switch1Id": 3, "variableValid": True, "variableId": 2,
                           "variableValue": 1},
            "moveRoute": ROUTE_WITH_IDS, "list": commands}
    data["Map001.json"]["events"].append({"id": 99, "name": "IDS", "x": 1, "y": 1, "pages": [page]})
    return data


def mutated(data: dict, rng: random.Random) -> dict:
    """The same shapes with whole numbers in `parameters` replaced by small random ones, so that IDs collide."""
    data = copy.deepcopy(data)

    def walk(value, in_parameters=False):
        if isinstance(value, dict):
            for key, item in value.items():
                if key == "parameters" and isinstance(item, list):
                    for i, entry in enumerate(item):
                        if type(entry) is int and rng.random() < 0.6:
                            item[i] = rng.randint(1, SPREAD)
                        else:
                            walk(entry)
                else:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
    walk(data)
    return data


def same(walk) -> None:
    for kind in (SWITCH, VARIABLE):
        for number in (*IDS, 500):
            new, old = scan(walk, kind, number), reference_scan.scan(walk, kind, number)
            assert new == old, f"{kind} {number}: {new} != {old}"


class IndexTests(unittest.TestCase):
    def test_the_corpus_scans_the_same(self):
        same(walker.walk_files(project_data()))

    def test_lists_with_every_way_of_naming_an_id_scan_the_same_and_are_not_empty(self):
        walk = walker.walk_files(with_ids(project_data()))
        same(walk)
        found = scan(walk, VARIABLE, 2)
        self.assertTrue(found.hits and found.ranges and found.texts)
        self.assertTrue(scan(walk, SWITCH, 5).scripts and scan(walk, SWITCH, 3).hits)
        self.assertTrue(scan(walk, VARIABLE, 1).dynamic and scan(walk, SWITCH, 1).coverage.autonomous_routes)

    def test_many_randomly_changed_projects_scan_the_same(self):
        base = with_ids(project_data())
        for seed in range(60):
            walk = walker.walk_files(mutated(base, random.Random(seed)))
            same(walk)

    def test_a_scan_that_finds_something_in_the_randomised_projects_is_common(self):
        walk = walker.walk_files(mutated(with_ids(project_data()), random.Random(1)))
        total = sum(len(scan(walk, k, n).hits) + len(scan(walk, k, n).ranges) for k in (SWITCH, VARIABLE) for n in IDS)
        self.assertGreater(total, 20)

    def test_every_list_is_read_once_however_many_scans_follow(self):
        walk = walker.walk_files(with_ids(project_data()))
        counted = []
        real_command, real_route = scan_module._command_facts, scan_module._route_facts
        scan_module._command_facts = lambda l: (counted.append(l.path), real_command(l))[1]
        scan_module._route_facts = lambda l: (counted.append(l.path), real_route(l))[1]
        try:
            for number in IDS:
                scan(walk, SWITCH, number)
                scan(walk, VARIABLE, number)
        finally:
            scan_module._command_facts, scan_module._route_facts = real_command, real_route
        self.assertEqual(len(counted), len(walk.lists))

    def test_lists_a_later_read_reuses_keep_their_facts(self):
        from rpg_story_adjuster.project import read_parts, join_parts
        import tempfile
        from pathlib import Path
        from tests.corpus import write_corpus
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_corpus(Path(tmp) / "data", with_ids(project_data()))
            first = read_parts(folder, keep=True)
            scan(join_parts(first)[0], SWITCH, 3)
            again = read_parts(folder, first, keep=True)
            walk = join_parts(again)[0]
            self.assertTrue(all(l.memo.get("scan") for l in walk.lists))
            same(walk)

    def test_a_long_script_block_puts_each_reference_on_its_own_line(self):
        lines = [c(355, 0, ["// start"])] + [c(655, 0, [f"$gameVariables.value({n % 5 + 1}); // {n}"]) for n in range(400)]
        data = project_data()
        data["Map001.json"]["events"].append({"id": 98, "name": "BIG", "x": 1, "y": 1, "pages": [
            {"conditions": {}, "moveRoute": ROUTE_WITH_IDS, "list": lines + [c(0, 0)]}]})
        walk = walker.walk_files(data)
        same(walk)
        found = scan(walk, VARIABLE, 3)
        self.assertEqual(len({t.index for t in found.scripts}), len(found.scripts))      # one line each

    def test_a_changed_file_gets_facts_of_its_own(self):
        before = walker.walk_files(with_ids(project_data()))
        old = scan(before, SWITCH, 3)
        data = with_ids(project_data())
        data["Map001.json"]["events"][-1]["pages"][0]["list"][0] = c(121, 0, [3, 3, 0])
        after = walker.walk_files(data)
        self.assertEqual(scan(after, SWITCH, 3), reference_scan.scan(after, SWITCH, 3))
        self.assertEqual(scan(before, SWITCH, 3), old)


if __name__ == "__main__":
    unittest.main()
