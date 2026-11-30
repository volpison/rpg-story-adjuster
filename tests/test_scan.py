import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.model import Problem  # noqa: E402
from rpg_story_adjuster.scan import SWITCH, VARIABLE, Hit, RangeHit, scan  # noqa: E402
from rpg_story_adjuster.walker import walk_files  # noqa: E402
from tests.fixtures import command, project_data, route_step  # noqa: E402


def walk_of(*commands, extra=None):
    """A walk of one map with one event page holding the commands (and a terminating command 0)."""
    page = {"conditions": {}, "moveRoute": {"list": [{"code": 0, "parameters": []}]},
            "list": list(commands) + [command(0, [])]}
    data = {"Map001.json": {"events": [None, {"id": 1, "name": "E", "pages": [page]}]}}
    data.update(extra or {})
    return walk_files(data)


def summary(result):
    return [(h.code, h.use, h.slots) for h in result.hits]


class SwitchTests(unittest.TestCase):
    def test_control_switches_of_one_id_is_a_hit_that_sets_it(self):
        r = scan(walk_of(command(121, [24, 24, 0])), SWITCH, 24)
        self.assertEqual(summary(r), [(121, "set", (0, 1))])
        self.assertEqual(r.ranges, ())

    def test_a_range_that_contains_the_id_is_reported_apart(self):
        r = scan(walk_of(command(121, [20, 30, 1])), SWITCH, 24)
        self.assertEqual(r.hits, ())
        self.assertEqual([(x.first, x.last, x.slots) for x in r.ranges], [(20, 30, (0, 1))])

    def test_the_edges_of_a_range_count(self):
        w = walk_of(command(121, [20, 30, 0]))
        self.assertEqual(len(scan(w, SWITCH, 20).ranges), 1)
        self.assertEqual(len(scan(w, SWITCH, 30).ranges), 1)
        self.assertEqual(len(scan(w, SWITCH, 19).ranges) + len(scan(w, SWITCH, 31).ranges), 0)

    def test_a_branch_tests_a_switch(self):
        r = scan(walk_of(command(111, [0, 28, 0])), SWITCH, 28)
        self.assertEqual(summary(r), [(111, "condition", (1,))])

    def test_a_self_switch_branch_and_a_variable_branch_are_not_switches(self):
        w = walk_of(command(111, [2, "A", 0]), command(111, [1, 28, 0, 5, 0]))
        self.assertEqual(scan(w, SWITCH, 28).hits, ())

    def test_a_switch_number_is_not_matched_in_the_variable_scan_and_back(self):
        w = walk_of(command(121, [7, 7, 0]), command(122, [7, 7, 0, 0, 1]))
        self.assertEqual([h.code for h in scan(w, SWITCH, 7).hits], [121])
        self.assertEqual([h.code for h in scan(w, VARIABLE, 7).hits], [122])


class VariableTests(unittest.TestCase):
    def test_the_target_the_operand_and_the_branch(self):
        w = walk_of(
            command(122, [4, 4, 0, 0, 100]),                 # sets 4 to a constant
            command(122, [9, 9, 0, 1, 4]),                   # sets 9 from variable 4
            command(111, [1, 4, 0, 10, 1]),                  # tests 4 against a constant
            command(111, [1, 9, 1, 4, 0]),                   # tests 9 against variable 4
        )
        r = scan(w, VARIABLE, 4)
        self.assertEqual(summary(r), [(122, "set", (0, 1)), (122, "read", (4,)),
                                      (111, "condition", (1,)), (111, "condition", (3,))])

    def test_a_constant_that_equals_the_id_is_not_a_hit(self):
        w = walk_of(command(122, [5, 5, 0, 0, 4]), command(111, [1, 5, 0, 4, 0]), command(125, [0, 0, 4]),
                    command(126, [3, 0, 0, 4]), command(122, [5, 5, 0, 2, 4, 6]), command(122, [5, 5, 0, 3, 0, 4, 0]))
        self.assertEqual(scan(w, VARIABLE, 4).hits, ())

    def test_every_command_that_reads_a_variable_through_its_operand(self):
        w = walk_of(command(125, [0, 1, 4]), command(126, [3, 0, 1, 4]), command(127, [3, 0, 1, 4, False]),
                    command(311, [0, 1, 0, 1, 4, True]), command(317, [0, 1, 0, 0, 1, 4]),
                    command(331, [0, 0, 1, 4, False]))
        self.assertEqual([(h.code, h.slots) for h in scan(w, VARIABLE, 4).hits],
                         [(125, (2,)), (126, (3,)), (127, (3,)), (311, (4,)), (317, (5,)), (331, (3,))])

    def test_designation_by_variable(self):
        w = walk_of(command(201, [1, 3, 4, 5, 0, 0]), command(203, [1, 1, 4, 5, 0]), command(301, [1, 4, True, False]),
                    command(231, [1, "pic", 0, 1, 4, 5, 100, 100, 255, 0]), command(285, [8, 0, 1, 4, 5]))
        r = scan(w, VARIABLE, 4)
        self.assertEqual([(h.code, h.slots, h.use) for h in r.hits],
                         [(201, (2,), "read"), (203, (2,), "read"), (301, (1,), "read"), (231, (4,), "read"),
                          (285, (3,), "read")])

    def test_commands_that_write_a_variable(self):
        w = walk_of(command(103, [4, 6]), command(104, [4, 0]), command(285, [4, 0, 0, 1, 1]))
        self.assertEqual([(h.code, h.use) for h in scan(w, VARIABLE, 4).hits],
                         [(103, "set"), (104, "set"), (285, "set")])

    def test_a_variable_range_and_one_variable_commands(self):
        w = walk_of(command(122, [1, 10, 0, 0, 0]))
        r = scan(w, VARIABLE, 4)
        self.assertEqual((len(r.hits), len(r.ranges)), (0, 1))

    def test_values_that_are_not_whole_numbers_are_never_a_match(self):
        w = walk_of(command(121, [True, True, 0]), command(122, [4.0, 4.0, 0, 0, 1]),
                    command(111, [0, "4", 0]), command(111, [1, True, 0, 1, 0]))
        self.assertEqual(scan(w, SWITCH, 1).hits + scan(w, VARIABLE, 4).hits + scan(w, VARIABLE, 1).hits, ())


class ResultTests(unittest.TestCase):
    def test_hits_carry_where_they_are(self):
        r = scan(walk_files(project_data()), SWITCH, 24)
        first, second = r.hits          # event 1's second page, and event 3 (which shares that page's commands)
        self.assertIsInstance(first, Hit)
        self.assertEqual((first.file, first.label, first.index, first.command),
                         ("Map001.json", "Map001.json · event 1 (Innkeeper) · page 2", 0, "Control Switches"))
        self.assertEqual(first.path, ("events", 1, "pages", 1, "list", 0))
        self.assertEqual(second.label, "Map001.json · event 3 · page 1")
        self.assertEqual(r.files, ["Map001.json"])

    def test_the_other_files_are_searched_too(self):
        r = scan(walk_files(project_data()), SWITCH, 5)
        self.assertEqual([(h.file, h.index) for h in r.hits], [("Troops.json", 0)])

    def test_nothing_found_is_an_empty_result_not_an_error(self):
        r = scan(walk_files(project_data()), SWITCH, 999)
        self.assertEqual((r.hits, r.ranges), ((), ()))

    def test_arguments_are_checked(self):
        for kind, id_ in (("item", 1), (SWITCH, 0), (SWITCH, -1), (SWITCH, True), (VARIABLE, "1"), (VARIABLE, 1.0)):
            with self.subTest(kind=kind, id_=id_):
                with self.assertRaises(ValueError):
                    scan(walk_files({}), kind, id_)

    def test_scanning_does_not_change_the_walk(self):
        w = walk_files(project_data())
        before = [(l.path, tuple(l.records)) for l in w.lists]
        scan(w, VARIABLE, 4)
        self.assertEqual([(l.path, tuple(l.records)) for l in w.lists], before)


class CoverageTests(unittest.TestCase):
    def test_counts_and_gaps(self):
        r = scan(walk_files(project_data()), VARIABLE, 1)
        c = r.coverage
        self.assertEqual((c.lists, c.commands), (5, 16))
        self.assertEqual(c.gaps, {})                        # the route command is read through its route
        self.assertEqual(c.route_lists, 4)                  # one inside the 205, three of pages' own movement
        self.assertEqual(c.autonomous_routes, 3)
        self.assertEqual(c.unknown, {})

    def test_plugin_commands_are_gaps(self):
        c = scan(walk_of(command(357, ["Plugin", "Cmd", "", {}]), command(356, ["Foo 1"])), SWITCH, 1).coverage
        self.assertEqual(c.gaps, {356: 1, 357: 1})

    def test_unknown_codes_are_counted_and_known_harmless_ones_are_not(self):
        w = walk_of(command(230, [60]), command(250, [{}]), command(9999, []), command(9999, []), command(777, []))
        c = scan(w, SWITCH, 1).coverage
        self.assertEqual(c.unknown, {777: 1, 9999: 2})

    def test_movement_route_steps_are_not_read_as_event_commands(self):
        # a route step whose code is the same number as a table command (121) must not be scanned as one
        route = {"list": [route_step(121, [24, 24, 0]), {"code": 0}], "repeat": False, "skippable": False, "wait": True}
        r = scan(walk_of(command(205, [-1, route])), SWITCH, 24)
        self.assertEqual(r.hits, ())
        self.assertEqual(r.coverage.unknown_steps, {121: 1})   # and it is not a route step either

    def test_problems_of_the_walk_are_carried_into_the_result(self):
        w = walk_files({"Map001.json": {"events": [None, {"id": 1, "pages": [{"list": [5]}]}]}})
        c = scan(w, SWITCH, 1).coverage
        self.assertEqual(len(c.problems), 1)
        self.assertIsInstance(c.problems[0], Problem)


if __name__ == "__main__":
    unittest.main()


class ScriptAndTextTests(unittest.TestCase):
    def test_a_script_command_names_a_switch(self):
        r = scan(walk_of(command(355, ["$gameSwitches.setValue(10, true);"])), SWITCH, 10)
        self.assertEqual([(t.code, t.where, t.how, t.number) for t in r.scripts], [(355, "script", "set", 10)])
        self.assertEqual(scan(walk_of(command(355, ["$gameSwitches.setValue(10, true);"])), SWITCH, 11).scripts, ())

    def test_continuation_lines_are_joined_and_the_hit_is_on_the_right_line(self):
        w = walk_of(command(355, ["var a = 1;"]), command(655, ["$gameVariables.value("]),
                    command(655, ["12)"]))
        r = scan(w, VARIABLE, 12)
        self.assertEqual([(t.code, t.index, t.number) for t in r.scripts], [(655, 2, 12)])

    def test_a_655_after_something_else_does_not_join_an_old_script(self):
        w = walk_of(command(355, ["$gameVariables.value("]), command(121, [1, 1, 0]), command(655, ["12)"]))
        self.assertEqual(scan(w, VARIABLE, 12).scripts, ())

    def test_any_other_command_ends_a_script(self):
        w = walk_of(command(355, ["$gameVariables.value("]), command(205, [0, {"list": [], "repeat": False}]),
                    command(655, ["12)"]))
        r = scan(w, VARIABLE, 12)
        self.assertEqual(r.scripts, ())
        self.assertEqual(len(r.dynamic), 1)

    def test_script_conditions_and_operands(self):
        w = walk_of(command(111, [12, "$gameSwitches.value(5)"]),
                    command(122, [1, 1, 0, 4, "$gameVariables.value(5)"]))
        self.assertEqual([t.code for t in scan(w, SWITCH, 5).scripts], [111])
        self.assertEqual([t.code for t in scan(w, VARIABLE, 5).scripts], [122])

    def test_a_script_hit_is_not_a_slot_hit(self):
        r = scan(walk_of(command(355, ["$gameSwitches.value(10)"])), SWITCH, 10)
        self.assertEqual((r.hits, r.ranges), ((), ()))

    def test_dynamic_references_are_listed_for_their_kind_only(self):
        w = walk_of(command(355, ["$gameVariables.value(x); $gameSwitches.value(y)"]))
        self.assertEqual(len(scan(w, VARIABLE, 3).dynamic), 1)
        self.assertEqual(scan(w, VARIABLE, 3).dynamic[0].number, None)
        self.assertEqual(len(scan(w, SWITCH, 3).dynamic), 1)

    def test_message_text_codes_are_variable_only(self):
        w = walk_of(command(101, [" ", 0, 0, 2, "\\V[9]"]), command(401, ["Gold: \\V[9]"]),
                    command(102, [["\\v[9] a", "b"], 0, 0, 2, 0]), command(405, ["\\V[9]"]))
        r = scan(w, VARIABLE, 9)
        self.assertEqual(sorted(t.code for t in r.texts), [101, 102, 401, 405])
        self.assertEqual(scan(w, SWITCH, 9).texts, ())

    def test_other_text_codes_are_not_found(self):
        w = walk_of(command(401, ["\\n[2] \\c[6] \\S[9]"]))
        self.assertEqual(scan(w, VARIABLE, 9).texts, ())
        self.assertEqual(scan(w, SWITCH, 9).texts, ())


class ConditionTests(unittest.TestCase):
    def walk(self):
        page = {"conditions": {"switch1Valid": True, "switch1Id": 7, "switch2Valid": True, "switch2Id": 8,
                               "variableValid": True, "variableId": 7, "variableValue": 1},
                "list": [command(0, [])]}
        troop = {"id": 1, "name": "T", "members": [], "pages": [{"conditions": {"switchValid": True,
                                                                                "switchId": 7}, "list": []}]}
        ce = {"id": 1, "name": "C", "trigger": 2, "switchId": 7, "list": []}
        enemy = {"id": 1, "name": "E", "actions": [{"conditionType": 6, "conditionParam1": 7}]}
        return walk_files({"Map001.json": {"events": [None, {"id": 1, "name": "X", "pages": [page]}]},
                           "Troops.json": [None, troop], "CommonEvents.json": [None, ce],
                           "Enemies.json": [None, enemy]})

    def test_switch_7_is_a_condition_in_four_places_and_variable_7_in_one(self):
        r = scan(self.walk(), SWITCH, 7)
        self.assertEqual(sorted(c.file for c in r.conditions),
                         ["CommonEvents.json", "Enemies.json", "Map001.json", "Troops.json"])
        self.assertEqual((r.hits, r.ranges), ((), ()))
        v = scan(self.walk(), VARIABLE, 7)
        self.assertEqual([c.what for c in v.conditions], ["page condition (variable is at least a value)"])

    def test_the_hit_points_at_the_number(self):
        r = scan(self.walk(), SWITCH, 8)
        self.assertEqual([c.path for c in r.conditions], [("events", 1, "pages", 0, "conditions", "switch2Id")])

    def test_nothing_found_is_empty(self):
        self.assertEqual(scan(self.walk(), SWITCH, 99).conditions, ())


class RouteTests(unittest.TestCase):
    def route(self, *steps):
        return {"list": list(steps) + [{"code": 0, "indent": None}], "repeat": False, "skippable": False,
                "wait": True}

    def test_switch_on_and_off_steps_inside_a_set_movement_route(self):
        w = walk_of(command(205, [-1, self.route(route_step(1), route_step(27, [11]), route_step(28, [12]))]))
        r = scan(w, SWITCH, 11)
        self.assertEqual([(h.code, h.use, h.slots, h.step, h.index) for h in r.hits], [(27, "set", (0,), True, 1)])
        self.assertEqual([h.code for h in scan(w, SWITCH, 12).hits], [28])
        self.assertEqual(scan(w, VARIABLE, 11).hits, ())

    def test_the_hit_path_points_at_the_number_inside_the_command(self):
        w = walk_of(command(205, [-1, self.route(route_step(27, [11]))]))
        self.assertEqual(scan(w, SWITCH, 11).hits[0].path,
                         ("events", 1, "pages", 0, "list", 0, "parameters", 1, "list", 0))

    def test_a_pages_own_movement_is_read(self):
        page = {"conditions": {}, "list": [command(0, [])],
                "moveRoute": self.route(route_step(27, [11]), route_step(45, ["$gameVariables.value(3)"]))}
        w = walk_files({"Map001.json": {"events": [None, {"id": 1, "name": "E", "pages": [page]}]}})
        self.assertEqual(len(scan(w, SWITCH, 11).hits), 1)
        r = scan(w, VARIABLE, 3)
        self.assertEqual([(t.code, t.step, t.number) for t in r.scripts], [(45, True, 3)])

    def test_the_505_lines_are_not_counted_again(self):
        route = self.route(route_step(27, [11]))
        w = walk_of(command(205, [-1, route]), command(505, [route_step(27, [11])]))
        self.assertEqual(len(scan(w, SWITCH, 11).hits), 1)

    def test_other_steps_hold_no_id_and_a_step_without_parameters_is_fine(self):
        w = walk_of(command(205, [-1, self.route(route_step(29, [11]), route_step(30, [11]), route_step(27))]))
        r = scan(w, SWITCH, 11)
        self.assertEqual((r.hits, r.coverage.unknown_steps), ((), {}))

    def test_a_route_script_with_a_computed_number_is_dynamic(self):
        w = walk_of(command(205, [-1, self.route(route_step(45, ["$gameSwitches.value(n)"]))]))
        self.assertEqual(len(scan(w, SWITCH, 3).dynamic), 1)

    def test_unknown_step_codes_are_counted(self):
        w = walk_of(command(205, [-1, self.route(route_step(99, [1]), route_step(99, [1]))]))
        self.assertEqual(scan(w, SWITCH, 1).coverage.unknown_steps, {99: 2})

