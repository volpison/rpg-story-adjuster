"""The command table against commands copied from a real MZ project (ten maps, the common events and the troops of a real game).

Only the parameters of commands that carry IDs are kept here: no dialogue text, no map data. Each case is a
command exactly as MZ's editor saved it, so a layout invented from the code cannot pass by agreeing with itself.
"""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.commands import table  # noqa: E402
from tests.test_command_table import plain  # noqa: E402

# (code, parameters as saved by the editor, expected roles)
REAL = [
    (111, [0, 28, 0], [("switch", 1)]),                                  # switch 28 is ON
    (111, [1, 4, 0, 10, 1], [("variable", 1)]),                          # variable 4 >= constant 10
    (111, [1, 10, 0, 1, 0], [("variable", 1)]),                          # variable 10 == constant 1
    (111, [2, "A", 0], []),                                              # self switch "A": a letter, not an ID
    (111, [12, "$gamePlayer.regionId() == 1"], [("script", 1)]),
    (121, [24, 24, 0], [("switch_range", 0, 1)]),
    (121, [25, 25, 1], [("switch_range", 0, 1)]),
    (122, [4, 4, 0, 3, 0, 17, 0], [("variable_range", 0, 1)]),           # game data: item 17's count, 17 is no variable
    (122, [10, 10, 0, 3, 0, 27, 0], [("variable_range", 0, 1)]),
    (122, [21, 21, 0, 0, 3], [("variable_range", 0, 1)]),                # constant 3
    (122, [22, 22, 1, 0, 1], [("variable_range", 0, 1)]),                # add constant 1
    (125, [0, 0, 100], []),                                              # gold +100: constant
    (126, [17, 0, 0, 5], []),                                            # item 17 +5: constant
    (127, [22, 0, 0, 1, False], []),
    (128, [21, 0, 0, 1, False], []),
    (201, [0, 6, 44, 40, 0, 0], []),                                     # direct transfer: map 6, x 44, y 40
    (231, [1, "LightGradient", 0, 0, 0, 0, 100, 100, 255, 0], []),       # picture at constant 0, 0
    (111, [11, "ok", 0], []),                                            # button test: a name, not an ID
    (122, [2, 2, 0, 2, 17, 23], [("variable_range", 0, 1)]),             # random between 17 and 23: no ID
    (126, [30, 1, 0, 5], []),                                            # item 30 -5: constant
    (232, [2, 0, 0, 0, 96, 0, 100, 100, 255, 0, 30, True, 1], []),       # picture moved to constant 96, 0
    (311, [0, 2, 1, 1, 2, True], [("variable", 4)]),                     # actor 2 HP -= variable 2: a variable operand
    (312, [0, 0, 0, 0, 2], []),
    (313, [0, 2, 0, 37], []),
    (314, [0, 0], []),
    (318, [0, 1, 0, 8], []),
    (301, [0, 10, True, False], []),                                     # troop 10 by direct designation
    (355, ["var mapid = $gameMap._mapId;"], [("script", 0)]),
    (655, ["var eventid = 8;"], [("script", 0)]),
]

# Codes seen in the real maps that hold no switch, variable or script (so they need no table entry).
HOLD_NO_ID = {0, 108, 205, 505, 117, 118, 119, 123, 138, 211, 212, 213, 214, 221, 222, 223, 230, 235, 242, 243, 244,
              246, 250, 283, 352, 402, 404, 408, 411, 412, 601, 602, 604}
# Seen in the real maps and not yet read (none: move routes are read as route lists).
SEEN_GAPS = set()


class RealCommandTests(unittest.TestCase):
    def test_real_commands(self):
        for code, params, expected in REAL:
            with self.subTest(code=code, params=params):
                self.assertEqual(plain(table.roles_for(code, params)), expected)

    def test_every_code_seen_in_real_maps_is_accounted_for(self):
        seen = {c for c, _, _ in REAL} | HOLD_NO_ID | SEEN_GAPS | {101, 401}
        for code in seen:
            with self.subTest(code=code):
                self.assertTrue(table.get(code) is not None or code in table.KNOWN_GAPS or code in HOLD_NO_ID)

    def test_codes_that_hold_no_id_are_not_registered(self):
        self.assertEqual(sorted(HOLD_NO_ID & set(table.codes())), [])


if __name__ == "__main__":
    unittest.main()
