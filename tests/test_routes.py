import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import blocks, printer, routes  # noqa: E402
from rpg_story_adjuster.patch import same_json  # noqa: E402
from rpg_story_adjuster.parser import parse_commands as read_commands  # noqa: E402
from tests.test_blocks import from_file  # noqa: E402

END = {"code": 0, "indent": 0, "parameters": []}


def move(code, *params):
    return {"code": code, "parameters": list(params), "indent": None} if params else {"code": code, "indent": None}


def route_records(commands, character=-1, indent=0, repeat=False, skippable=False, wait=True, list_last=False, **extra):
    params, conts = routes.build(character, repeat, skippable, wait, list_last, commands)
    head = {"code": 205, "indent": indent, "parameters": params}
    head.update(extra)
    return [head] + [{"code": 505, "indent": indent, "parameters": c} for c in conts]


def lines_of(records):
    out = printer.print_commands(blocks.lift(from_file(*records, END)))
    assert same_json(read_commands(out), [*records, END]), out
    return out


class CommandWordTests(unittest.TestCase):
    def test_every_command_without_parameters_has_its_words_and_reads_back(self):
        for code, words in routes._WORDS.items():
            with self.subTest(words):
                obj = move(code)
                self.assertEqual(routes.say_command(obj), words)
                self.assertEqual(routes.unsay_command(words), obj)

    def test_the_commands_with_parameters(self):
        cases = ((move(14, 1, -2), "jump x=1 y=-2"), (move(15, 30), "wait 30"), (move(27, 5), "switch ON 5"),
                 (move(28, 5), "switch OFF 5"), (move(29, 4), "speed 4"), (move(30, 3), "frequency 3"),
                 (move(41, "!$Boy", 2), 'image "!$Boy" index=2'), (move(42, 128), "opacity 128"),
                 (move(43, 1), "blend additive"), (move(43, 7), "blend 7"),
                 (move(44, {"name": "Push", "volume": 90, "pitch": 100, "pan": 0}), 'play se "Push" volume=90 pitch=100 pan=0'),
                 (move(45, "this.x += 1; \"q\""), 'script "this.x += 1; \\"q\\""'))
        for obj, line in cases:
            with self.subTest(line):
                self.assertEqual(routes.say_command(obj), line)
                self.assertTrue(same_json(routes.unsay_command(line), obj))

    def test_anything_else_is_a_raw_line_with_the_object(self):
        for obj in ({"code": 16, "indent": None, "x": 1}, {"code": 16, "indent": 1.5}, {"code": 16, "indent": True},
                    {"code": 16, "indent": "0"}, {"code": 15, "parameters": [5], "indent": 0, "x": 1},
                    {"indent": 0, "code": 16}, {"code": 16, "parameters": [], "indent": None}, {"code": 15, "parameters": [-1], "indent": None},
                    {"code": 15, "parameters": [1.5], "indent": None}, {"code": 99, "indent": None},
                    {"code": 45, "parameters": [5], "indent": None}, {"code": 15, "indent": None}, {"code": "1"},
                    {"code": 15, "indent": 0}, {"code": 15}):
            with self.subTest(obj=obj):
                line = routes.say_command(obj)
                self.assertTrue(line.startswith("raw "), line)
                self.assertTrue(same_json(routes.unsay_command(line), obj))

    def test_other_indent_shapes_have_a_suffix_and_read_back_exactly(self):
        for obj, line in (({"code": 2, "indent": 0}, "move left @indent=0"),
                          ({"code": 17}, "turn left @noindent"),
                          ({"code": 15, "parameters": [3]}, "wait 3 @noindent"),
                          ({"code": 15, "parameters": [5], "indent": 0}, "wait 5 @indent=0"),
                          ({"code": 27, "parameters": [402], "indent": 2}, "switch ON 402 @indent=2"),
                          ({"code": 45, "parameters": ["a @indent=0"], "indent": None}, 'script "a @indent=0"'),
                          ({"code": 45, "parameters": ["a"], "indent": 0}, 'script "a" @indent=0')):
            with self.subTest(line):
                self.assertEqual(routes.say_command(obj), line)
                self.assertTrue(same_json(routes.unsay_command(line), obj))

    def test_a_route_with_such_commands_prints_without_raw_lines(self):
        commands = [{"code": 17}, {"code": 15, "parameters": [3]}, {"code": 2, "indent": 0}, move(16)]
        out = lines_of(route_records(commands))
        self.assertEqual(out[1:5], ["  turn left @noindent", "  wait 3 @noindent", "  move left @indent=0", "  turn down"])

    def test_unsay_refuses_what_is_not_a_command(self):
        for line in ("", "move", "move down now", "wait", "wait 05", "wait -1", "switch ON", "raw", "raw [1]", "raw {",
                     "jump x=1", "script x", "move down @indent=", "move down @indent=01", "move down @indent=-0", "move down @noindent @indent=0",
                     "move down @indent=0 ", "move down  @noindent", "move  down", "Move down"):
            with self.subTest(line):
                self.assertIsNone(routes.unsay_command(line))


class RouteTests(unittest.TestCase):
    def test_a_route_prints_once_and_the_505_lines_are_rebuilt(self):
        out = lines_of(route_records([move(16), move(15, 30), move(27, 5), move(1)]))
        self.assertEqual(out, ["set movement route character=-1 repeat=false skippable=false wait=true",
                               "  turn down", "  wait 30", "  switch ON 5", "  move down", "end route"])

    def test_flags_character_extras_and_an_empty_route(self):
        out = lines_of(route_records([], character=0, repeat=True, skippable=True, wait=False, collapsed=True))
        self.assertEqual(out, ['set movement route character=0 repeat=true skippable=true wait=false @{"collapsed":true}',
                               "end route"])

    def test_a_route_whose_list_comes_last_is_written_with_list_last(self):
        records = route_records([move(16)], list_last=True)
        self.assertEqual(list(records[0]["parameters"][1])[-1], "list")
        out = lines_of(records)
        self.assertEqual(out[0], "set movement route character=-1 repeat=false skippable=false wait=true list_last")
        self.assertEqual(routes.unsay_head("set movement route character=-1 repeat=false skippable=false wait=true  list_last")[5],
                         "  list_last")             # not read as the flag: left over, which the caller refuses

    def test_inside_a_block_with_its_indent(self):
        records = [{"code": 111, "indent": 0, "parameters": [0, 1, 0]}, *route_records([move(2)], indent=1),
                   {"code": 0, "indent": 1, "parameters": []}, {"code": 412, "indent": 0, "parameters": []}]
        out = lines_of(records)
        self.assertEqual(out, ["if switch 1 is ON", "  set movement route character=-1 repeat=false skippable=false wait=true",
                               "    move left", "  end route", "end if"])

    def test_unusual_route_commands_are_raw_lines_inside_the_route(self):
        odd = {"code": 15, "parameters": [5], "indent": 0, "x": 1}
        out = lines_of(route_records([move(16), odd]))
        self.assertEqual(out[2], '  raw {"code":15,"parameters":[5],"indent":0,"x":1}')

    def test_what_cannot_be_rebuilt_exactly_stays_a_raw_command_with_raw_lines(self):
        good = route_records([move(16), move(1)])
        cases = {
            "a 505 line that is not the route's": [good[0], good[1], dict(good[2], parameters=[move(2)])],
            "a missing 505 line": good[:2],
            "an extra 505 line": good + [dict(good[2])],
            "a 505 line with another key order": [good[0], good[1], {"parameters": good[2]["parameters"], "code": 505, "indent": 0}],
            "a route with yet another key order": [dict(good[0], parameters=[-1, {"skippable": False, "repeat": False,
                                                                                   "wait": True, "list": good[0]["parameters"][1]["list"]}]),
                                                    good[1], good[2]],
            "a route list without its end": [dict(good[0], parameters=[-1, dict(good[0]["parameters"][1], list=[move(16)])]), good[1]],
            "a flag that is not a boolean": [dict(good[0], parameters=[-1, dict(good[0]["parameters"][1], wait=1)]), good[1], good[2]],
            "a character that is not a number": [dict(good[0], parameters=["a", good[0]["parameters"][1]]), good[1], good[2]],
            "no route": [dict(good[0], parameters=[-1])],
        }
        for name, records in cases.items():
            with self.subTest(name):
                out = lines_of(records)
                self.assertTrue(out[0].startswith(("raw 205 ", "raw list")), out)
                self.assertFalse(any(line.startswith("set movement route") for line in out))

    def test_a_route_command_that_is_not_an_object_makes_the_command_raw(self):
        for bad in ("x", None, 5, [1]):
            with self.subTest(bad=bad):
                params, conts = routes.build(-1, False, False, True, False, [move(16)])
                params[1]["list"][0] = bad
                records = [{"code": 205, "indent": 0, "parameters": params}, {"code": 505, "indent": 0, "parameters": [bad]}]
                self.assertTrue(lines_of(records)[0].startswith("raw 205 "))


if __name__ == "__main__":
    unittest.main()
