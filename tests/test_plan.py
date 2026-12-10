import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.plan import make_plan  # noqa: E402
from rpg_story_adjuster.walker import walk_files  # noqa: E402
from tests.fixtures import command, route_step  # noqa: E402
from tests.test_scan import walk_of  # noqa: E402

S, V = "switch", "variable"


def paths(plan):
    return [(c.path, c.old, c.new) for c in plan.changes]


class PlanTests(unittest.TestCase):
    def test_a_simple_plan_names_the_number_to_replace(self):
        plan = make_plan(walk_of(command(121, [10, 10, 0]), command(111, [0, 10, 0])), [(S, 10, 47)])
        self.assertTrue(plan.ok)
        base = ("events", 1, "pages", 0, "list")
        self.assertEqual(sorted(paths(plan)), sorted([
            (base + (0, "parameters", 0), 10, 47), (base + (0, "parameters", 1), 10, 47),
            (base + (1, "parameters", 1), 10, 47)]))

    def test_a_range_of_one_changes_both_numbers(self):
        plan = make_plan(walk_of(command(121, [10, 10, 0])), [(S, 10, 47)])
        self.assertEqual(len(plan.changes), 2)
        self.assertIn("range of one", plan.changes[0].what)

    def test_conditions_and_route_steps_are_planned_too(self):
        page = {"conditions": {"switch1Valid": True, "switch1Id": 10}, "list": [command(0, [])],
                "moveRoute": {"list": [route_step(27, [10]), {"code": 0, "indent": None}]}}
        w = walk_files({"Map001.json": {"events": [None, {"id": 1, "name": "E", "pages": [page]}]}})
        plan = make_plan(w, [(S, 10, 47)])
        self.assertEqual(sorted(p for p, _, _ in paths(plan)),
                         sorted([("events", 1, "pages", 0, "conditions", "switch1Id"),
                                 ("events", 1, "pages", 0, "moveRoute", "list", 0, "parameters", 0)]))

    def test_switch_and_variable_with_the_same_number_are_different(self):
        w = walk_of(command(121, [5, 5, 0]), command(122, [5, 5, 0, 0, 1]))
        self.assertEqual(len(make_plan(w, [(S, 5, 8)]).changes), 2)         # 121's two numbers
        self.assertEqual(len(make_plan(w, [(V, 5, 8)]).changes), 2)         # 122's two numbers
        both = make_plan(w, [(S, 5, 8), (V, 5, 9)])
        self.assertEqual(sorted({c.new for c in both.changes}), [8, 9])

    def test_a_new_number_that_is_used_is_refused(self):
        w = walk_of(command(121, [10, 10, 0]), command(121, [47, 47, 1]))
        plan = make_plan(w, [(S, 10, 47)])
        self.assertFalse(plan.ok)
        self.assertEqual(plan.changes, ())
        self.assertIn("Switch 47 is already used (1 command)", plan.conflicts[0])

    def test_a_swap_and_a_chain_are_allowed(self):
        w = walk_of(command(121, [10, 10, 0]), command(121, [47, 47, 1]))
        swap = make_plan(w, [(S, 10, 47), (S, 47, 10)])
        self.assertTrue(swap.ok)
        self.assertEqual(sorted((c.old, c.new) for c in swap.changes), [(10, 47)] * 2 + [(47, 10)] * 2)
        chain = make_plan(w, [(S, 10, 47), (S, 47, 48)])
        self.assertTrue(chain.ok)

    def test_a_swap_is_still_refused_when_a_script_names_the_new_number(self):
        w = walk_of(command(121, [10, 10, 0]), command(121, [47, 47, 1]),
                    command(355, ["$gameSwitches.value(47)"]))
        plan = make_plan(w, [(S, 10, 47), (S, 47, 10)])
        self.assertFalse(plan.ok)
        self.assertIn("1 script", plan.conflicts[0])

    def test_a_range_that_contains_the_new_number_blocks_it(self):
        plan = make_plan(walk_of(command(121, [10, 10, 0]), command(121, [40, 50, 1])), [(S, 10, 47)])
        self.assertIn("1 range that contains it", plan.conflicts[0])

    def test_a_range_that_contains_the_old_number_is_split_not_left(self):
        plan = make_plan(walk_of(command(121, [10, 10, 0]), command(121, [5, 15, 1])), [(S, 10, 47)])
        self.assertTrue(plan.ok)
        self.assertEqual(plan.left, ())
        self.assertEqual([s.pieces for s in plan.splits], [((5, 9), (47, 47), (11, 15))])
        self.assertFalse(plan.needs_confirmation)

    def test_scripts_and_messages_are_left_computed_ones_only_warn(self):
        w = walk_of(command(121, [10, 10, 0]), command(355, ["$gameSwitches.value(10)"]),
                    command(355, ["$gameSwitches.value(n)"]))
        plan = make_plan(w, [(S, 10, 47)])
        self.assertEqual(sorted(i.category for i in plan.left), ["computed", "script"])
        self.assertTrue(plan.needs_confirmation)
        only_computed = make_plan(walk_of(command(121, [10, 10, 0]), command(355, ["$gameSwitches.value(n)"])),
                                  [(S, 10, 47)])
        self.assertFalse(only_computed.needs_confirmation)
        self.assertTrue(only_computed.warnings)
        msg = make_plan(walk_of(command(122, [4, 4, 0, 0, 1]), command(401, ["\\V[4] gold"])), [(V, 4, 9)])
        self.assertEqual([i.category for i in msg.left], ["message"])

    def test_the_game_limit_is_enforced(self):
        w = walk_of(command(121, [10, 10, 0]))
        plan = make_plan(w, [(S, 10, 201)], limits={"switch": 200})
        self.assertFalse(plan.ok)
        self.assertIn("the game has only 200 switches", plan.conflicts[0])
        self.assertIn("would be ignored by the game", plan.conflicts[0])
        self.assertTrue(make_plan(w, [(S, 10, 200)], limits={"switch": 200}).ok)
        self.assertTrue(make_plan(w, [(S, 10, 5000)], limits={}).ok)         # System.json did not say

    def test_the_pairs_are_checked_as_a_whole(self):
        w = walk_of(command(121, [10, 10, 0]))
        for pairs, text in (([], "No numbers"), ([(S, 10, 10)], "are the same"), ([(S, 0, 3)], "start at 1"),
                            ([(S, 10, 3), (S, 10, 4)], "appears 2 times as the old"),
                            ([(S, 10, 3), (S, 11, 3)], "appears 2 times as the new"),
                            ([("item", 1, 2)], "not a switch or a variable"), ([(S, True, 3)], "start at 1")):
            with self.subTest(pairs=pairs):
                plan = make_plan(w, pairs)
                self.assertFalse(plan.ok)
                self.assertTrue(any(text in c for c in plan.conflicts), plan.conflicts)
                self.assertEqual(plan.changes, ())

    def test_an_unused_old_number_says_there_is_nothing_to_change(self):
        plan = make_plan(walk_of(command(121, [10, 10, 0])), [(S, 99, 100)])
        self.assertTrue(plan.ok)
        self.assertEqual(plan.changes, ())
        self.assertIn("nothing to change", plan.warnings[0])

    def test_signatures_travel_with_the_plan_and_the_walk_is_not_changed(self):
        w = walk_of(command(121, [10, 10, 0]))
        before = [(l.path, tuple(l.records)) for l in w.lists]
        plan = make_plan(w, [(S, 10, 47)], signatures={"Map001.json": "abc"})
        self.assertEqual(plan.signatures, {"Map001.json": "abc"})
        self.assertEqual([(l.path, tuple(l.records)) for l in w.lists], before)



class PathTests(unittest.TestCase):
    """Every planned path must lead, in the file's own JSON, to the whole number that is to be replaced."""

    def resolve(self, data, path):
        for step in path:
            data = data[step]
        return data

    def test_every_path_points_at_the_old_number(self):
        from tests.fixtures import project_data
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][0]["moveRoute"]["list"].insert(0, route_step(27, [4]))
        data["Enemies.json"] = [None, {"id": 1, "name": "E", "actions": [{"conditionType": 6, "conditionParam1": 4}]}]
        data["CommonEvents.json"][1].update(trigger=2, switchId=4)
        w = walk_files(data)
        total = 0
        for kind, number in ((S, 4), (S, 24), (V, 4), (S, 28), (S, 1), (V, 1), (V, 17)):
            plan = make_plan(w, [(kind, number, 900)])
            for c in plan.changes:
                value = self.resolve(data[c.file], c.path)
                self.assertIs(type(value), int, c)
                self.assertEqual(value, number, c)
                total += 1
        self.assertGreater(total, 6)


class EditorCopyTests(unittest.TestCase):
    """A Switch ON / OFF step inside a Set Movement Route is also written as a 505 line; both must change."""

    def route(self):
        return {"list": [route_step(1), route_step(27, [10]), route_step(28, [10]), {"code": 0}], "repeat": False,
                "skippable": False, "wait": True}

    def data(self, copies=True):
        route = self.route()
        cmds = [command(205, [-1, route])]
        if copies:
            cmds += [command(505, [route["list"][0]]), command(505, [route["list"][1]]),
                     command(505, [route["list"][2]])]
        return {"Map001.json": {"events": [None, {"id": 1, "name": "E", "pages": [
            {"conditions": {}, "moveRoute": {"list": [route_step(27, [10]), {"code": 0}]},
             "list": cmds + [command(0, [])]}]}]}}

    def resolve(self, data, path):
        for step in path:
            data = data[step]
        return data

    def test_the_copies_change_with_the_steps_and_only_the_real_ones(self):
        data = self.data()
        plan = make_plan(walk_files(data), [(S, 10, 47)])
        self.assertTrue(plan.ok)
        # two steps in the 205, their two 505 copies, and the page's own movement step (no copy)
        self.assertEqual(len(plan.changes), 5)
        for c in plan.changes:
            self.assertEqual(self.resolve(data["Map001.json"], c.path), 10, c)
        copies = [c for c in plan.changes if "editor's copy" in c.what]
        self.assertEqual(sorted(c.where for c in copies), ["command 3", "command 4"])
        self.assertEqual(plan.warnings, ())

    def test_applying_all_the_planned_changes_keeps_the_copies_equal_to_the_steps(self):
        import copy
        data = self.data()
        plan = make_plan(walk_files(data), [(S, 10, 47)])
        changed = copy.deepcopy(data)
        for c in plan.changes:
            holder = self.resolve(changed["Map001.json"], c.path[:-1])
            holder[c.path[-1]] = c.new
        page = changed["Map001.json"]["events"][1]["pages"][0]
        steps = page["list"][0]["parameters"][1]["list"]
        copies = [r["parameters"][0] for r in page["list"] if r["code"] == 505]
        self.assertEqual(steps[:3], copies)

    def test_a_505_that_is_not_the_copy_is_left_and_warned_about(self):
        data = self.data()
        data["Map001.json"]["events"][1]["pages"][0]["list"][2]["parameters"] = [route_step(27, [99])]
        plan = make_plan(walk_files(data), [(S, 10, 47)])
        self.assertEqual(len([c for c in plan.changes if "editor's copy" in c.what]), 1)
        self.assertEqual(len(plan.warnings), 1)
        self.assertIn("editor's copy", plan.warnings[0])

    def test_without_505_lines_there_is_a_warning_not_a_crash(self):
        plan = make_plan(walk_files(self.data(copies=False)), [(S, 10, 47)])
        self.assertTrue(plan.ok)
        self.assertEqual(len(plan.warnings), 2)

    def test_a_pages_own_movement_needs_no_copy(self):
        data = self.data(copies=False)
        data["Map001.json"]["events"][1]["pages"][0]["list"] = [command(0, [])]
        plan = make_plan(walk_files(data), [(S, 10, 47)])
        self.assertEqual((len(plan.changes), plan.warnings), (1, ()))


class CoverageTests(unittest.TestCase):
    def test_the_holes_of_the_search_travel_with_the_plan(self):
        w = walk_files({"Map001.json": {"events": [None, {"id": 1, "pages": [
            {"conditions": {}, "list": [command(121, [10, 10, 0]), command(9999, []), 5]}]}]}})
        plan = make_plan(w, [(S, 10, 47)])
        self.assertTrue(plan.ok)
        self.assertEqual(plan.coverage.unknown, {9999: 1})
        self.assertEqual(len(plan.coverage.problems), 1)
        self.assertTrue(plan.incomplete)
        self.assertTrue(plan.needs_confirmation)

    def test_a_complete_search_is_not_incomplete(self):
        plan = make_plan(walk_of(command(121, [10, 10, 0])), [(S, 10, 47)])
        self.assertFalse(plan.incomplete)
        self.assertFalse(plan.needs_confirmation)


class LimitTests(unittest.TestCase):
    def test_the_patcher_maximum_is_enforced_even_when_the_game_does_not_say(self):
        from rpg_story_adjuster.patch import MAX_INT
        w = walk_of(command(121, [10, 10, 0]))
        self.assertFalse(make_plan(w, [(S, 10, MAX_INT + 1)]).ok)
        self.assertIn("too large", make_plan(w, [(S, 10, MAX_INT + 1)]).conflicts[0])
        self.assertTrue(make_plan(w, [(S, 10, MAX_INT)]).ok)
        self.assertFalse(make_plan(w, [(S, 10, 201)], limits={"switch": 200}).ok)


if __name__ == "__main__":
    unittest.main()
