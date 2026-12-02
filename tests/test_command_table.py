"""The command table against MZ's own definitions.

The cases below are written from the shapes MZ defines (the typed definitions in `rmmz-types`
`commands.d.ts`, and `Game_Interpreter` in `rmmz_objects.js`), one case per shape. They are the spec:
if the table changes, a case here must change with it, and the change needs a reason in the decision log.
Fixtures use the real MZ layout and never a layout invented from the code (see docs/technical/testing.md).

Each expected value is a tuple of (kind, index) or, for a range, (kind, first index, last index).
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.commands import table  # noqa: E402
from rpg_story_adjuster.commands.table import Role  # noqa: E402

V = "variable"
S = "switch"
VR = "variable_range"
SR = "switch_range"

# (code, parameters, expected roles, what the case shows)
SPEC = [
    # --- 121 Control Switches: [start, end, 0 ON | 1 OFF]
    (121, [10, 10, 0], [(SR, 0, 1)], "one switch"),
    (121, [10, 20, 1], [(SR, 0, 1)], "a range of switches"),
    # --- 122 Control Variables: [start, end, operation, operandType, operand ...]
    (122, [5, 5, 0, 0, 100], [(VR, 0, 1)], "set to a constant: the 100 is not an ID"),
    (122, [5, 5, 0, 1, 7], [(VR, 0, 1), (V, 4)], "set to another variable"),
    (122, [308, 308, 2, 0, 100], [(VR, 0, 1)], "the README's example: Variable[308] -= 100"),
    (122, [5, 9, 1, 2, 1, 6], [(VR, 0, 1)], "random between 1 and 6: no ID"),
    (122, [5, 5, 0, 3, 0, 3], [(VR, 0, 1)], "game data (an item count): the 3 is an item ID, not a variable"),
    (122, [5, 5, 0, 3, 3, 1, 4], [(VR, 0, 1)], "game data (actor, parameter): actor ID, not a variable"),
    (122, [5, 5, 0, 4, "$gameVariables.value(3)"], [(VR, 0, 1), ("script", 4)], "script operand"),
    # --- 111 Conditional Branch: [type, ...]
    (111, [0, 10, 0], [(S, 1)], "switch is ON"),
    (111, [0, 10, 1], [(S, 1)], "switch is OFF"),
    (111, [1, 5, 0, 10, 0], [(V, 1)], "variable == a constant 10: the 10 is not an ID"),
    (111, [1, 5, 0, 10, 1], [(V, 1)], "variable >= a constant 10: comparison 1 must not turn the 10 into an ID"),
    (111, [1, 5, 0, 7, 5], [(V, 1)], "variable != a constant"),
    (111, [1, 5, 1, 7, 0], [(V, 1), (V, 3)], "variable == another variable"),
    (111, [1, 5, 1, 7, 3], [(V, 1), (V, 3)], "variable > another variable"),
    (111, [2, "A", 0], [], "self switch: a letter, not an ID"),
    (111, [3, 30, 0], [], "timer"),
    (111, [4, 1, 0], [], "actor is in the party: an actor ID"),
    (111, [4, 1, 3, 5], [], "actor knows a skill: actor and skill IDs"),
    (111, [5, 1, 0], [], "enemy appeared"),
    (111, [6, 0, 2], [], "character facing a direction"),
    (111, [7, 100, 0], [], "gold"),
    (111, [8, 3], [], "party has an item: an item ID"),
    (111, [9, 3, False], [], "party has a weapon"),
    (111, [10, 3, False], [], "party has an armor"),
    (111, [11, "ok", 0], [], "button"),
    (111, [12, "$gameSwitches.value(4)"], [("script", 1)], "script condition"),
    (111, [13, 0], [], "vehicle"),
    # --- 103, 104: [variable, ...]
    (103, [12, 4], [(V, 0)], "Input Number stores into a variable"),
    (104, [12, 2], [(V, 0)], "Select Item stores into a variable"),
    # --- 125-128: operand type 0 constant, 1 variable
    (125, [0, 0, 100], [], "Change Gold by a constant"),
    (125, [1, 1, 9], [(V, 2)], "Change Gold by a variable"),
    (126, [3, 0, 0, 5], [], "Change Items by a constant: item 3 and amount 5 are not variables"),
    (126, [3, 0, 1, 5], [(V, 3)], "Change Items by a variable"),
    (127, [3, 1, 0, 5, False], [], "Change Weapons by a constant"),
    (127, [3, 1, 1, 5, False], [(V, 3)], "Change Weapons by a variable"),
    (128, [3, 1, 1, 5, True], [(V, 3)], "Change Armors by a variable"),
    # --- 201 Transfer Player: [designation, map, x, y, direction, fade]
    (201, [0, 2, 12, 8, 0, 0], [], "direct: map 2 at 12, 8 are constants"),
    (201, [1, 20, 21, 22, 0, 0], [(V, 1), (V, 2), (V, 3)], "by variables"),
    # --- 202 Set Vehicle Location: [vehicle, designation, map, x, y]
    (202, [0, 0, 2, 12, 8], [], "direct"),
    (202, [0, 1, 20, 21, 22], [(V, 2), (V, 3), (V, 4)], "by variables"),
    # --- 203 Set Event Location: [event, designation, x, y, direction]
    (203, [1, 0, 12, 8, 2], [], "direct"),
    (203, [1, 1, 21, 22, 2], [(V, 2), (V, 3)], "by variables"),
    (203, [1, 2, 3, 0, 2], [], "exchange with another event: an event ID"),
    # --- 231, 232 pictures: designation at 3, x at 4, y at 5
    (231, [1, "Pic", 0, 0, 100, 50, 100, 100, 255, 0], [], "Show Picture direct"),
    (231, [1, "Pic", 0, 1, 21, 22, 100, 100, 255, 0], [(V, 4), (V, 5)], "Show Picture by variables"),
    (232, [1, "Pic", 0, 0, 100, 50, 100, 100, 255, 0, 60, True], [], "Move Picture direct"),
    (232, [1, "Pic", 0, 1, 21, 22, 100, 100, 255, 0, 60, True], [(V, 4), (V, 5)], "Move Picture by variables"),
    # --- 285 Get Location Info: [variable, type, designation, x, y]
    (285, [9, 0, 0, 4, 5], [(V, 0)], "direct: the result variable only"),
    (285, [9, 0, 1, 21, 22], [(V, 0), (V, 3), (V, 4)], "by variables"),
    # --- 301 Battle Processing: [designation, troop, canEscape, canLose]
    (301, [0, 5, False, False], [], "a fixed troop"),
    (301, [1, 20, False, False], [(V, 1)], "a troop from a variable"),
    (301, [2, 0, False, False], [], "a random troop"),
    # --- actor commands: [actorMode, actor, ...]; mode 1 reads the actor ID from a variable
    (311, [0, 1, 0, 0, 100, False], [], "Change HP of a fixed actor by a constant"),
    (311, [1, 20, 0, 0, 100, False], [(V, 1)], "Change HP of the actor in a variable"),
    (311, [0, 1, 0, 1, 9, False], [(V, 4)], "Change HP by a variable"),
    (311, [1, 20, 1, 1, 9, True], [(V, 1), (V, 4)], "actor from a variable and amount from a variable"),
    (312, [1, 20, 1, 1, 9], [(V, 1), (V, 4)], "Change MP"),
    (326, [0, 1, 1, 1, 9], [(V, 4)], "Change TP"),
    (315, [1, 20, 0, 0, 10, True], [(V, 1)], "Change EXP"),
    (316, [0, 1, 0, 1, 9, True], [(V, 4)], "Change Level"),
    (313, [0, 1, 0, 4], [], "Change State of a fixed actor: 4 is a state ID"),
    (313, [1, 20, 0, 4], [(V, 1)], "Change State of the actor in a variable"),
    (314, [1, 20], [(V, 1)], "Recover All"),
    (318, [1, 20, 0, 7], [(V, 1)], "Change Skill: 7 is a skill ID"),
    (317, [0, 1, 2, 0, 0, 5], [], "Change Parameter by a constant"),
    (317, [0, 1, 2, 0, 1, 9], [(V, 5)], "Change Parameter by a variable"),
    (317, [1, 20, 2, 0, 1, 9], [(V, 1), (V, 5)], "Change Parameter: actor and amount from variables"),
    # --- enemy commands: [enemy, operation, operandType, operand ...]
    (331, [0, 0, 0, 100, False], [], "Change Enemy HP by a constant"),
    (331, [0, 0, 1, 9, False], [(V, 3)], "Change Enemy HP by a variable"),
    (332, [0, 1, 1, 9], [(V, 3)], "Change Enemy MP"),
    (342, [0, 1, 1, 9], [(V, 3)], "Change Enemy TP"),
    # --- text and scripts
    (101, ["Actor1", 0, 0, 2, "\\V[3]"], [("text", 4)], "Show Text: the speaker name accepts text codes"),
    (102, [["Yes", "\\V[3] gold"], 1, 0, 2, 0], [("text", 0)], "Show Choices"),
    (401, ["You have \\V[3] gold"], [("text", 0)], "text line"),
    (405, ["\\V[3]"], [("text", 0)], "scrolling text line"),
    (355, ["$gameVariables.setValue(3, 1)"], [("script", 0)], "script line"),
    (655, ["$gameSwitches.value(3)"], [("script", 0)], "script continuation line"),
]


def plain(roles):
    return [(r.kind, r.index) if r.end_index is None else (r.kind, r.index, r.end_index) for r in roles]


class SpecTests(unittest.TestCase):
    def test_every_shape_mz_defines(self):
        for code, params, expected, why in SPEC:
            with self.subTest(code=code, params=params, why=why):
                self.assertEqual(plain(table.roles_for(code, params)), expected)

    def test_every_registered_code_has_a_spec_case(self):
        covered = {code for code, _, _, _ in SPEC}
        self.assertEqual(sorted(set(table.codes()) - covered), [])

    def test_every_spec_case_is_for_a_registered_code(self):
        self.assertEqual(sorted({c for c, _, _, _ in SPEC} - set(table.codes())), [])

    def test_a_code_cannot_be_registered_and_a_known_gap(self):
        self.assertEqual(sorted(set(table.codes()) & set(table.KNOWN_GAPS)), [])

    def test_known_gaps_say_why(self):
        for code, reason in table.KNOWN_GAPS.items():
            self.assertTrue(reason.strip(), code)


class RegressionTests(unittest.TestCase):
    """The first attempt's table put the operand type last for 111 and 122, so these real commands were misread."""

    def test_a_constant_operand_is_never_a_variable(self):
        # if Variable[5] >= 10 (a constant): the 10 sits at index 3 and must not be reported
        self.assertEqual(plain(table.roles_for(111, [1, 5, 0, 10, 1])), [(V, 1)])

    def test_a_variable_operand_is_found_in_a_condition(self):
        # if Variable[5] == Variable[7]
        self.assertIn((V, 3), plain(table.roles_for(111, [1, 5, 1, 7, 0])))

    def test_a_variable_operand_is_found_in_control_variables(self):
        # Variable[5] = Variable[7]
        self.assertIn((V, 4), plain(table.roles_for(122, [5, 5, 0, 1, 7])))


class RobustnessTests(unittest.TestCase):
    GARBAGE = [[], [None], ["x"], [1], [1, 2], [1.5, 2.5, 3.5], [True, True, True], [None] * 12,
               ["a", "b", "c", "d", "e", "f"], [[], {}, [], {}], [-1, -1, -1, -1, -1, -1, -1]]

    def test_odd_parameters_never_raise_and_never_point_outside_the_list(self):
        for code in table.codes():
            for params in self.GARBAGE:
                with self.subTest(code=code, params=params):
                    for r in table.roles_for(code, params):
                        last = r.end_index if r.end_index is not None else r.index
                        self.assertLess(last, len(params))

    def test_a_flag_that_is_json_true_is_not_the_number_one(self):
        self.assertEqual(table.roles_for(201, [True, 1, 2, 3, 0, 0]), ())

    def test_unknown_codes_are_left_alone(self):
        self.assertEqual(table.roles_for(9999, [1, 2, 3]), ())
        self.assertIsNone(table.get(9999))

    def test_parameters_that_are_not_a_list(self):
        self.assertEqual(table.roles_for(122, None), ())
        self.assertEqual(table.roles_for(122, "abc"), ())

    def test_a_role_must_have_a_known_kind_and_the_right_end(self):
        with self.assertRaises(ValueError):
            Role("colour", 0)
        with self.assertRaises(ValueError):
            Role("variable", 0, 1)
        with self.assertRaises(ValueError):
            Role("variable_range", 0)


# (code, parameters, [(slot, use), ...]): what the command does with each ID slot it holds
USES = [
    (121, [10, 20, 0], [(0, "set")]),
    (122, [5, 5, 0, 0, 100], [(0, "set")]),
    (122, [5, 5, 0, 1, 7], [(0, "set"), (4, "read")]),
    (111, [0, 10, 0], [(1, "condition")]),
    (111, [1, 5, 0, 10, 0], [(1, "condition")]),
    (111, [1, 5, 1, 7, 0], [(1, "condition"), (3, "condition")]),
    (103, [4, 6], [(0, "set")]),
    (104, [4, 2], [(0, "set")]),
    (285, [9, 0, 1, 3, 4], [(0, "set"), (3, "read"), (4, "read")]),
    (125, [0, 1, 7], [(2, "read")]),
    (126, [3, 0, 1, 7], [(3, "read")]),
    (201, [1, 3, 4, 5, 0, 0], [(1, "read"), (2, "read"), (3, "read")]),
    (231, [1, "x", 0, 1, 4, 5, 100, 100, 255, 0], [(4, "read"), (5, "read")]),
    (301, [1, 6, True, False], [(1, "read")]),
    (311, [1, 6, 0, 1, 2, True], [(1, "read"), (4, "read")]),
    (331, [0, 0, 1, 7], [(3, "read")]),
]


class UseTests(unittest.TestCase):
    def test_what_each_command_does_with_its_ids(self):
        for code, params, expected in USES:
            with self.subTest(code=code, params=params):
                roles = [r for r in table.roles_for(code, params) if r.kind not in ("script", "text")]
                self.assertEqual([(r.index, r.use) for r in roles], expected)

    def test_scripts_and_text_have_their_own_use(self):
        self.assertEqual([r.use for r in table.roles_for(355, ["x"])], ["script"])
        self.assertEqual([r.use for r in table.roles_for(101, ["", 0, 0, 2, "Name"])], ["text"])

    def test_every_registered_command_that_writes_a_variable_or_switch_says_so(self):
        # the engine writes a switch or variable in 121, 122, 285 and, through the message windows, 103 and 104
        setters = {code for code in table.codes()
                   for params in ([0, 0, 0, 0, 0, 0, 0],) if any(r.use == "set" for r in table.roles_for(code, params))}
        self.assertEqual(setters, {103, 104, 121, 122, 285})

    def test_role_validation_of_use(self):
        with self.assertRaises(ValueError):
            Role("variable", 0, use="write")
        self.assertEqual(Role("script", 0).use, "script")


class CoverageTests(unittest.TestCase):
    def test_every_code_is_in_exactly_one_class(self):
        classes = [set(table.codes()), set(table.KNOWN_GAPS), set(table.NO_ID)]
        for i, a in enumerate(classes):
            for b in classes[i + 1:]:
                self.assertEqual(a & b, set())

    def test_coverage_of(self):
        self.assertEqual([table.coverage_of(c) for c in (122, 205, 356, 230, 0, 412, 9999, 1)],
                         ["table", "no_id", "gap", "no_id", "no_id", "no_id", "unknown", "unknown"])

    def test_the_engine_handlers_are_all_accounted_for(self):
        """Of the 113 command handlers in the engine's Game_Interpreter: 26 touch a switch or variable (all in
        the table), 78 touch nothing (NO_ID), 205 runs a movement route (its steps are in ROUTE_STEPS), 2 are
        gaps (356, 357), and 5 are registered for text, script or input (101, 102, 103, 104, 355).
        26 + 78 + 1 + 2 + 5 = 112 + 1 for 205 counted in NO_ID = 113. The codes 401, 405, 655 and 657 have no handler
        of their own (the engine reads them as part of 101, 105 and 355), nor has 505."""
        touching = set(table.codes()) - {101, 102, 103, 104, 355, 401, 405, 655}
        self.assertEqual(len(touching), 26)
        no_id_with_handler = table.NO_ID - {0, 404, 408, 412, 604, 605, 505, 657}
        self.assertEqual(len(no_id_with_handler), 80)          # 79 that touch nothing, and 205 (the route)
        self.assertIn(205, no_id_with_handler)

    def test_route_steps_that_hold_an_id_or_a_script(self):
        """Game_Character.processMoveCommand: Switch ON (27) and Switch OFF (28) call $gameSwitches.setValue
        with params[0]; Script (45) evals params[0]. No other step of 0 to 45 reads params as an ID."""
        self.assertEqual(sorted(table.ROUTE_STEPS), [27, 28, 45])
        self.assertEqual(table.route_step(27)[1], Role("switch", 0, use="set"))
        self.assertEqual(table.route_step(45)[1].kind, "script")
        self.assertIsNone(table.route_step(29))


if __name__ == "__main__":
    unittest.main()
