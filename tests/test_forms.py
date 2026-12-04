import itertools
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import blocks, forms, printer  # noqa: E402
from rpg_story_adjuster.patch import same_json  # noqa: E402
from rpg_story_adjuster.parser import parse_commands as read_commands  # noqa: E402
from tests.test_blocks import from_file  # noqa: E402

END = {"code": 0, "indent": 0, "parameters": []}


class SwitchTests(unittest.TestCase):
    def test_the_words(self):
        for params, line in (([321, 321, 1], "set switch 321 = OFF"), ([10, 12, 0], "set switch 10..12 = ON"),
                             ([0, 0, 0], "set switch 0 = ON")):
            with self.subTest(line):
                self.assertEqual(forms.say(121, params), line)
                self.assertEqual(forms.unsay(line), (121, params, ""))

    def test_what_the_words_cannot_say_exactly_is_none(self):
        for params in ([5, 4, 0], [-1, 3, 0], [1, 1, 2], [1, 1], [1, 1, 0, 0], [1.0, 1, 0], [True, 1, 0],
                       [1, 1, False], ["1", 1, 0], None, "x", {}):
            with self.subTest(params=params):
                self.assertIsNone(forms.say(121, params))


class VariableTests(unittest.TestCase):
    CASES = (
        ([74, 74, 0, 0, 0], "set variable 74 = 0"),
        ([5, 5, 1, 0, -3], "set variable 5 += -3"),
        ([72, 72, 0, 2, 1, 4], "set variable 72 = random 1..4"),
        ([72, 72, 0, 2, -3, 4], "set variable 72 = random -3..4"),
        ([5, 5, 1, 1, 6], "set variable 5 += variable 6"),
        ([1301, 1301, 0, 3, 7, 2, 0], "set variable 1301 = game data type=7 param1=2 param2=0"),
        ([9, 9, 0, 4, "$gameParty.gold()"], 'set variable 9 = script "$gameParty.gold()"'),
        ([1, 3, 5, 0, 2], "set variable 1..3 %= 2"),
    )

    def test_the_words(self):
        for params, line in self.CASES:
            with self.subTest(line):
                self.assertEqual(forms.say(122, params), line)
                self.assertEqual(forms.unsay(line), (122, params, ""))

    def test_every_operator(self):
        for op, word in enumerate(("=", "+=", "-=", "*=", "/=", "%=")):
            self.assertEqual(forms.say(122, [3, 3, op, 0, 1]), f"set variable 3 {word} 1")

    def test_what_the_words_cannot_say_exactly_is_none(self):
        for params in ([1, 1, 6, 0, 1], [1, 1, -1, 0, 1], [1, 1, 0, 5, 1], [1, 1, 0, 0], [1, 1, 0, 0, 1, 2],
                       [1, 1, 0, 2, 1], [1, 1, 0, 3, 1, 2], [1, 1, 0, 1, -1], [1, 1, 0, 0, 1.5], [1, 1, 0, 0, True],
                       [1, 1, 0, 4, 5], [1, 1, 0, 4, ["x"]], [3, 2, 0, 0, 1], [1, 1, 0, 0, "1"], [], None):
            with self.subTest(params=params):
                self.assertIsNone(forms.say(122, params))

    def test_a_script_is_a_json_string_so_anything_in_it_stays_on_one_line(self):
        for text in ('a "q" \\ b', "line\nbreak\ttab", "é ☃ ", " @{\"x\":1}", "| pipe |", "a b\u0085c", "",
                     "lone\ud800"):
            with self.subTest(text=text):
                params = [4, 4, 0, 4, text]
                line = forms.say(122, params)
                self.assertIsNotNone(line)
                self.assertNotIn("\n", line)
                line.encode("utf-8")
                self.assertTrue(same_json(forms.unsay(line)[1], params))

    def test_unsay_leaves_what_follows_the_command(self):
        self.assertEqual(forms.unsay('set variable 9 = script "a @{b}" @{"k":1}'),
                         (122, [9, 9, 0, 4, "a @{b}"], ' @{"k":1}'))
        self.assertEqual(forms.unsay('set switch 1 = ON @{"k":1}'), (121, [1, 1, 0], ' @{"k":1}'))

    def test_unsay_refuses_what_is_not_a_form(self):
        for line in ("set", "set switch", "set switch 01 = ON", "set switch 1 = on", "set variable 1 = 007",
                     "set variable 1 = +5", "set variable 1 = ", 'set variable 1 = script "open', "raw 121 [1,1,0]",
                     "set variable 1 = random 1..", "set variable 1 ~= 2"):
            with self.subTest(line):
                read = forms.unsay(line)
                self.assertTrue(read is None or read[2] != "", read)

    def test_say_then_unsay_is_exact_over_many_shapes(self):
        values = (0, 1, 7, -3, 1301)
        for start, end, op, operand in itertools.product(values, values, range(-1, 7), values):
            for kind, tail in ((0, [operand]), (1, [operand]), (2, [operand, end]), (3, [operand, start, end])):
                params = [start, end, op, kind] + tail
                line = forms.say(122, params)
                if line is not None:
                    self.assertTrue(same_json(forms.unsay(line)[1], params), (params, line))


class BranchTests(unittest.TestCase):
    CASES = (
        ([0, 71, 1], "if switch 71 is OFF"),
        ([0, 5, 0], "if switch 5 is ON"),
        ([1, 71, 0, 0, 2], "if variable 71 <= 0"),
        ([1, 4, 0, 10, 1], "if variable 4 >= 10"),
        ([1, 4, 0, -5, 5], "if variable 4 != -5"),
        ([1, 4, 1, 6, 0], "if variable 4 == variable 6"),
        ([1, 4, 0, 3, 3], "if variable 4 > 3"),
        ([1, 4, 0, 3, 4], "if variable 4 < 3"),
        ([2, "A", 0], 'if self switch "A" is ON'),
        ([2, "D", 1], 'if self switch "D" is OFF'),
        ([6, -1, 8], "if character -1 faces up"),
        ([6, 0, 2], "if character 0 faces down"),
        ([6, 3, 5], "if character 3 faces 5"),
        ([7, 100, 0], "if gold >= 100"),
        ([7, 0, 1], "if gold <= 0"),
        ([7, -5, 2], "if gold < -5"),
        ([8, 33], "if has item 33"),
        ([11, "ok", 0], 'if button "ok" is pressed'),
        ([11, "shift", 1], 'if button "shift" is triggered'),
        ([11, "tab", 2], 'if button "tab" is repeated'),
        ([11, "x", 7], 'if button "x" is 7'),
        ([12, '$gameActors.actor(25).name() == "A"'], 'if script "$gameActors.actor(25).name() == \\"A\\""'),
    )

    def test_the_words(self):
        for params, line in self.CASES:
            with self.subTest(line):
                self.assertEqual(forms.say(111, params), line)
                self.assertEqual(forms.unsay(line), (111, params, ""))

    def test_kinds_without_words_and_odd_shapes_are_none(self):
        for params in ([4, 1, 0], [3, 0], [4], [0, 5, 2], [0, -1, 0], [0, 5],
                       [0, 5, 0, 0], [1, 4, 2, 6, 0], [1, 4, 1, -1, 0], [1, 4, 0, 1, 6], [1, 4, 0, 1, -1], [1, 4, 0, 1],
                       [1, 4, 0, 1.5, 0], [1, True, 0, 1, 0], [2, "A", 2], [2, 5, 0], [2, "A"], [6, -1], [6, 1.5, 2], [7, 1, 3], [7, 1, -1], [7, 1.5, 0], [8, -1], [8, 1, 2], [11, 5, 0], [11, "ok"], [11, "ok", 0.5], [12], [12, 5], [12, "a", "b"], [0.0, 5, 0], [], None):
            with self.subTest(params=params):
                self.assertIsNone(forms.say(111, params))

    def test_a_script_condition_keeps_extras_apart(self):
        line = 'if script "a @{b}"'
        self.assertEqual(forms.unsay(line + ' @{"k":1}'), (111, [12, "a @{b}"], ' @{"k":1}'))

    def test_say_then_unsay_is_exact_over_many_shapes(self):
        values = (-1, 0, 1, 7, 71)
        for kind, a, b, c, d in itertools.product((0, 1, 2), values, (0, 1, 2), values, range(-1, 7)):
            for params in ([kind, a, b], [kind, a, b, c, d]):
                line = forms.say(111, params)
                if line is not None:
                    self.assertTrue(same_json(forms.unsay(line)[1], params), (params, line))


class TextAndChoiceTests(unittest.TestCase):
    TEXT = (
        (["", 0, 0, 2, ""], 'show text face="" index=0 background=window position=bottom speaker=""'),
        (["Actor1", 3, 1, 0, "Narrator"], 'show text face="Actor1" index=3 background=dim position=top speaker="Narrator"'),
        (["", 0, 2, 1, "A \"q\" é"], 'show text face="" index=0 background=transparent position=middle speaker="A \\"q\\" é"'),
        (["", 0, 7, -1, ""], 'show text face="" index=0 background=7 position=-1 speaker=""'),
    )
    CHOICES = (
        ([["Yes", "No"], -1, 1, 2, 0], 'show choices ["Yes", "No"] cancel=disallow default=1 position=right background=window'),
        ([["A", "B"], -2, 0, 0, 1], 'show choices ["A", "B"] cancel=branch default=0 position=left background=dim'),
        ([["A", "B"], 1, -1, 1, 2], 'show choices ["A", "B"] cancel=1 default=-1 position=middle background=transparent'),
        ([["a | b", ""], -3, 4, 9, 9], 'show choices ["a | b", ""] cancel=-3 default=4 position=9 background=9'),
        ([[], -1, 0, 2, 0], "show choices [] cancel=disallow default=0 position=right background=window"),
    )

    def test_the_words(self):
        for code, cases in ((101, self.TEXT), (102, self.CHOICES)):
            for params, line in cases:
                with self.subTest(line):
                    self.assertEqual(forms.say(code, params), line)
                    self.assertEqual(forms.unsay(line), (code, params, ""))

    def test_odd_shapes_are_none(self):
        for params in (["", 0, 0, 2], ["", 0, 0, 2, "", "x"], [1, 0, 0, 2, ""], ["", 0.0, 0, 2, ""], ["", True, 0, 2, ""],
                       ["", 0, 0, 2, None], ["", "0", 0, 2, ""], None, []):
            with self.subTest(params=params):
                self.assertIsNone(forms.say(101, params))
        for params in ([["a"], -1, 0, 2], [["a"], -1, 0, 2, 0, 0], [[1], -1, 0, 2, 0], [["a"], -1.0, 0, 2, 0],
                       [["a"], -1, False, 2, 0], ["a", -1, 0, 2, 0], [None, -1, 0, 2, 0], None, []):
            with self.subTest(params=params):
                self.assertIsNone(forms.say(102, params))

    def test_unsay_refuses_what_is_not_a_form(self):
        for line in ('show text face="" index=0 background=window position=bottom', 'show text face=x index=0',
                     'show text face="" index=0 background=Window position=bottom speaker=""',
                     'show text face="" index=00 background=window position=bottom speaker=""',
                     'show text face="" index=0 background=windowx position=bottom speaker=""',
                     'show choices ["a"] cancel=x default=0 position=left background=dim',
                     'show choices [1] cancel=branch default=0 position=left background=dim',
                     'show choices ["a"] cancel=branch default=0 position=left', "show choices", "show text"):
            with self.subTest(line):
                read = forms.unsay(line)
                self.assertTrue(read is None or read[2] != "", read)

    def test_extras_stay_apart_after_a_string_that_looks_like_them(self):
        line = 'show text face="a @{b}" index=0 background=window position=bottom speaker="c @{d}"'
        self.assertEqual(forms.unsay(line + ' @{"k":1}')[2], ' @{"k":1}')
        self.assertEqual(forms.unsay(line)[1][0], "a @{b}")

    def test_say_then_unsay_is_exact_over_many_shapes(self):
        ints = (-3, -2, -1, 0, 1, 2, 3)
        for a, b, c, d in itertools.product(ints, repeat=4):
            for code, params in ((101, ["f", a, b, c, "s"]), (102, [["x", "y"], a, b, c, d])):
                line = forms.say(code, params)
                self.assertIsNotNone(line)
                self.assertTrue(same_json(forms.unsay(line)[1], params), (params, line))


class TextPrintedTests(unittest.TestCase):
    def test_a_dialogue_with_choices_reads_back(self):
        records = [{"code": 101, "indent": 0, "parameters": ["", 0, 0, 2, "Mia"]},
                   {"code": 401, "indent": 0, "parameters": ["Go left? "]},
                   {"code": 401, "indent": 0, "parameters": [r"\C[2]or\C[0] right|"]},
                   {"code": 102, "indent": 0, "parameters": [["Left", "Right"], -2, 0, 2, 0]},
                   {"code": 402, "indent": 0, "parameters": [0, "Left"]},
                   {"code": 101, "indent": 1, "parameters": ["", 0, 0, 2, ""]},
                   {"code": 401, "indent": 1, "parameters": ["Left it is."]},
                   {"code": 0, "indent": 1, "parameters": []},
                   {"code": 402, "indent": 0, "parameters": [1, "Right"]}, {"code": 0, "indent": 1, "parameters": []},
                   {"code": 403, "indent": 0, "parameters": []}, {"code": 0, "indent": 1, "parameters": []},
                   {"code": 404, "indent": 0, "parameters": []}, END]
        out = printer.print_commands(blocks.lift(from_file(*records)))
        self.assertEqual(out[:3], ['show text face="" index=0 background=window position=bottom speaker="Mia"',
                                   "  |Go left? |", r"  |\C[2]or\C[0] right||"])
        self.assertEqual(out[3], 'show choices ["Left", "Right"] cancel=branch default=0 position=right background=window')
        self.assertIn("end choices", out)
        self.assertTrue(same_json(read_commands(out), records), out)

    def test_an_older_four_parameter_text_command_stays_raw_with_its_lines(self):
        records = [{"code": 101, "indent": 0, "parameters": ["", 0, 0, 2]},
                   {"code": 401, "indent": 0, "parameters": ["old"]}, END]
        out = printer.print_commands(blocks.lift(from_file(*records)))
        self.assertEqual(out, ['raw 101 ["", 0, 0, 2]', "  |old|"])
        self.assertTrue(same_json(read_commands(out), records))


class SmallFamiliesTests(unittest.TestCase):
    CASES = (
        (105, [2, False], "show scrolling text speed=2 no_fast=false"),
        (105, [-1, True], "show scrolling text speed=-1 no_fast=true"),
        (112, [], "loop"),
        (113, [], "break loop"),
        (117, [80], "call common event 80"),
        (118, ["LoopStart"], 'label "LoopStart"'),
        (118, [""], 'label ""'),
        (119, ["End \"x\" é"], 'jump to label "End \\"x\\" é"'),
        (230, [25], "wait 25"),
    )

    def test_the_words(self):
        for code, params, line in self.CASES:
            with self.subTest(line):
                self.assertEqual(forms.say(code, params), line)
                self.assertEqual(forms.unsay(line), (code, params, ""))
                self.assertEqual(forms.unsay(line + ' @{"k":1}'), (code, params, ' @{"k":1}'))

    def test_odd_shapes_are_none(self):
        for code, params in ((105, [2]), (105, [2, 0]), (105, [True, False]), (105, [2.0, False]), (112, [0]), (112, None),
                             (113, [None]), (117, [-1]), (117, [1.5]), (117, [True]), (117, []), (117, [1, 2]),
                             (118, [5]), (118, []), (118, ["a", "b"]), (119, None), (230, [-1]), (230, ["5"]), (230, [5, 0])):
            with self.subTest(code=code, params=params):
                self.assertIsNone(forms.say(code, params))

    def test_unsay_refuses_what_is_not_a_form(self):
        for line in ("loops", "loop x", "break", "break loop x", "wait", "wait 05", "wait 5x", "wait -1", "label", "label x",
                     'label "a" "b"x', "call common event", "call common event 1x", "show scrolling text speed=2 no_fast=1"):
            with self.subTest(line):
                read = forms.unsay(line)
                self.assertTrue(read is None or read[2] != "", read)

    def test_the_head_words_of_comment_and_script(self):
        self.assertEqual(forms.unsay_text_head("comment"), (108, ""))
        self.assertEqual(forms.unsay_text_head('script @{"k":1}'), (355, ' @{"k":1}'))
        for line in ("comments", "script x", "set variable 1 = script", "scripts"):
            self.assertIsNone(forms.unsay_text_head(line))


def sound(name="Push", volume=90, pitch=100, pan=0):
    return {"name": name, "volume": volume, "pitch": pitch, "pan": pan}


class MediaTests(unittest.TestCase):
    CASES = (
        (241, [sound("04_Trouble", 100, 150, 0)], 'play bgm "04_Trouble" volume=100 pitch=150 pan=0'),
        (245, [sound("Shower", 60, 100, -20)], 'play bgs "Shower" volume=60 pitch=100 pan=-20'),
        (249, [sound("", 0, 50, 0)], 'play me "" volume=0 pitch=50 pan=0'),
        (250, [sound()], 'play se "Push" volume=90 pitch=100 pan=0'),
        (242, [5], "fade out bgm 5"),
        (246, [0], "fade out bgs 0"),
        (243, [], "save bgm"),
        (244, [], "replay bgm"),
        (251, [], "stop se"),
        (231, [1, "LightGradient", 0, 0, 0, 0, 100, 100, 255, 0],
         'show picture 1 "LightGradient" origin=upper_left designation=direct x=0 y=0 scale_x=100 scale_y=100 opacity=255 blend=normal'),
        (231, [10, "A \"b\"", 1, 1, 3, 4, -100, 50, 0, 3],
         'show picture 10 "A \\"b\\"" origin=center designation=variables x=3 y=4 scale_x=-100 scale_y=50 opacity=0 blend=screen'),
        (231, [1, "x", 5, 2, 0, 0, 100, 100, 255, 9],
         'show picture 1 "x" origin=5 designation=2 x=0 y=0 scale_x=100 scale_y=100 opacity=255 blend=9'),
        (232, [2, 0, 0, 0, 96, 0, 100, 100, 255, 0, 30, True, 1],
         "move picture 2 origin=upper_left designation=direct x=96 y=0 scale_x=100 scale_y=100 opacity=255 blend=normal "
         "duration=30 wait=true easing=slow_start"),
        (235, [1], "erase picture 1"),
        (357, ["P", "Set", "Set Choice State", {"index": "1", "visible": "true"}],
         'plugin command "P" "Set" "Set Choice State" {"index":"1","visible":"true"}'),
        (357, ["P", "C", "", {}], 'plugin command "P" "C" "" {}'),
        (357, ["P", "C", "L", {"a": {"b": [1, 2.5, None, True]}, "é": "x @{y}"}],
         'plugin command "P" "C" "L" {"a":{"b":[1,2.5,null,true]},"é":"x @{y}"}'),
    )

    def test_the_words(self):
        for code, params, line in self.CASES:
            with self.subTest(line):
                self.assertEqual(forms.say(code, params), line)
                read = forms.unsay(line)
                self.assertEqual((read[0], read[2]), (code, ""))
                self.assertTrue(same_json(read[1], params))
                self.assertEqual(forms.unsay(line + ' @{"k":1}')[2], ' @{"k":1}')

    def test_odd_shapes_are_none(self):
        bad_sound = (sound(name=5), sound(volume=1.5), sound(pan=True), {"name": "a"}, {"volume": 1, "name": "a", "pitch": 1, "pan": 1},
                     dict(sound(), extra=1), "x", None)
        for code in (241, 245, 249, 250):
            for params in [[b] for b in bad_sound] + [[], [sound(), sound()]]:
                with self.subTest(code=code, params=params):
                    self.assertIsNone(forms.say(code, params))
        for code, params in ((242, [-1]), (242, [1.5]), (246, ["5"]), (243, [0]), (251, None), (235, [-1]), (235, [1, 2]),
                             (231, [1, "x", 0, 0, 0, 0, 100, 100, 255]), (231, [-1, "x", 0, 0, 0, 0, 100, 100, 255, 0]),
                             (231, [1, 5, 0, 0, 0, 0, 100, 100, 255, 0]), (231, [1, "x", 0, 0, 0, 0, 100.0, 100, 255, 0]),
                             (232, [2, 1, 0, 0, 96, 0, 100, 100, 255, 0, 30, True, 1]),
                             (232, [2, 0, 0, 0, 96, 0, 100, 100, 255, 0, 30, 1, 1]),
                             (232, [2, 0, 0, 0, 96, 0, 100, 100, 255, 0, 30, True]),
                             (357, ["P", "C", "L"]), (357, ["P", "C", "L", []]), (357, ["P", "C", 5, {}]), (357, ["P", "C", "L", None])):
            with self.subTest(code=code, params=params):
                self.assertIsNone(forms.say(code, params))

    def test_unsay_refuses_what_is_not_a_form(self):
        for line in ("play se", 'play se "a"', 'play se "a" volume=1 pitch=2', 'play se "a" volume=x pitch=2 pan=0',
                     'play sea "a" volume=1 pitch=2 pan=0', "fade out bgm", "fade out bgm 05", "save bgm x", "stop se now",
                     "show picture 1", 'show picture 1 "x" origin=left designation=direct x=0 y=0 scale_x=1 scale_y=1 opacity=1 blend=normal',
                     "erase picture -1", 'plugin command "P" "C" "L"', 'plugin command "P" "C" "L" []', 'plugin command "P" "C" "L" {"a":1',
                     "move picture 1 origin=upper_left"):
            with self.subTest(line):
                read = forms.unsay(line)
                self.assertTrue(read is None or read[2] != "", read)

    def test_say_then_unsay_is_exact_over_many_shapes(self):
        ints = (-1, 0, 1, 2, 3, 4)
        for a, b, c, d in itertools.product(ints, repeat=4):
            for code, params in ((231, [a, "n", b, c, d, a, b, c, d, a]),
                                 (232, [a, 0, b, c, d, a, b, c, d, a, b, bool(c), d])):
                line = forms.say(code, params)
                if line is not None:
                    self.assertTrue(same_json(forms.unsay(line)[1], params), (params, line))


class MediaPrintedTests(unittest.TestCase):
    def test_a_list_with_sounds_pictures_and_a_plugin_command_reads_back(self):
        records = [{"code": 250, "indent": 0, "parameters": [sound()]},
                   {"code": 231, "indent": 0, "parameters": [1, "P", 0, 0, 0, 0, 100, 100, 255, 0], "note": 1},
                   {"code": 357, "indent": 0, "parameters": ["Plug", "Cmd", "Do it", {"a": "1"}]},
                   {"code": 657, "indent": 0, "parameters": ["a = 1"]},
                   {"code": 357, "indent": 0, "parameters": ["Old", "Cmd", "Do it"]},
                   {"code": 657, "indent": 0, "parameters": ["weird\nline"]}, END]
        out = printer.print_commands(blocks.lift(from_file(*records)))
        self.assertEqual(out[0], 'play se "Push" volume=90 pitch=100 pan=0')
        self.assertTrue(out[1].endswith(' blend=normal @{"note":1}'))
        self.assertEqual(out[2:4], ['plugin command "Plug" "Cmd" "Do it" {"a":"1"}', "  |a = 1|"])
        self.assertEqual(out[4], 'raw 357 ["Old", "Cmd", "Do it"]')
        self.assertTrue(out[5].startswith("  raw 657 "))
        self.assertTrue(same_json(read_commands(out), records), out)


class ScreenTests(unittest.TestCase):
    CASES = (
        (221, [], "fade out screen"), (222, [], "fade in screen"), (214, [], "erase event"),
        (115, [], "exit event processing"),
        (223, [[-255, -255, -255, 0], 60, True], "tint screen [-255, -255, -255, 0] duration=60 wait=true"),
        (224, [[255, 255, 255, 51], 33, False], "flash screen [255, 255, 255, 51] duration=33 wait=false"),
        (225, [1, 1, 60, False], "shake screen power=1 speed=1 duration=60 wait=false"),
        (212, [-1, 33, True], "show animation character=-1 animation=33 wait=true"),
        (213, [0, 8, False], "show balloon character=0 balloon=8 wait=false"),
        (201, [0, 6, 44, 40, 0, 0], "transfer player designation=direct map=6 x=44 y=40 direction=retain fade=black"),
        (201, [1, 3, 4, 5, 8, 2], "transfer player designation=variables map=3 x=4 y=5 direction=up fade=none"),
        (201, [0, 6, 44, 40, 3, 9], "transfer player designation=direct map=6 x=44 y=40 direction=3 fade=9"),
    )

    def test_the_words(self):
        for code, params, line in self.CASES:
            with self.subTest(line):
                self.assertEqual(forms.say(code, params), line)
                read = forms.unsay(line)
                self.assertEqual((read[0], read[2]), (code, ""))
                self.assertTrue(same_json(read[1], params))
                self.assertEqual(forms.unsay(line + ' @{"k":1}')[2], ' @{"k":1}')

    def test_odd_shapes_are_none(self):
        for code, params in ((221, [0]), (115, None), (214, [None]),
                             (223, [[1, 2, 3], 1, True]), (223, [[1, 2, 3, 4, 5], 1, True]), (223, [[1, 2, 3, 4.5], 1, True]),
                             (223, [[1, 2, 3, 4], -1, True]), (223, [[1, 2, 3, 4], 1, 1]), (223, [[1, 2, 3, 4], 1]),
                             (224, [(1, 2, 3, 4), 1, True]), (224, ["x", 1, True]), (225, [1, 1, 60]), (225, [1, 1, 60, 0]),
                             (212, [-1, -2, True]), (212, [-1, 33]), (213, [0.5, 8, True]), (201, [0, 6, 44, 40, 0]),
                             (201, [0, 6, 44, 40, 0, 0, 0]), (201, [0, 6, 44, 40, 0.0, 0]), (201, [True, 6, 44, 40, 0, 0])):
            with self.subTest(code=code, params=params):
                self.assertIsNone(forms.say(code, params))

    def test_unsay_refuses_what_is_not_a_form(self):
        for line in ("fade out", "fade out screen now", "tint screen [1, 2, 3] duration=1 wait=true",
                     "tint screen [1, 2, 3, 4] duration=1", "tint screen [1, 2, 3, 4] duration=1 wait=yes",
                     "shake screen power=1 speed=1 duration=-1 wait=true", "transfer player designation=left map=1 x=1 y=1 direction=up fade=none",
                     "if character -1 faces", "if gold 5", "if gold >= ", "if has item", "if has item 01", 'if self switch A is ON',
                     'if self switch "A" is on'):
            with self.subTest(line):
                read = forms.unsay(line)
                self.assertTrue(read is None or read[2] != "", read)


class ChangeTests(unittest.TestCase):
    CASES = (
        (125, [1, 0, 9999999], "change gold -= 9999999"),
        (125, [0, 1, 5], "change gold += variable 5"),
        (125, [0, 0, -3], "change gold += -3"),
        (126, [96, 1, 0, 9999], "change items 96 -= 9999"),
        (126, [3, 0, 1, 7], "change items 3 += variable 7"),
        (127, [22, 0, 0, 1, False], "change weapons 22 += 1 include_equipment=false"),
        (128, [2, 1, 1, 4, True], "change armors 2 -= variable 4 include_equipment=true"),
        (301, [0, 21, False, False], "battle troop=21 can_escape=false can_lose=false"),
        (301, [1, 5, True, True], "battle variable=5 can_escape=true can_lose=true"),
        (301, [2, 0, True, False], "battle random_encounter can_escape=true can_lose=false"),
        (123, ["A", 0], 'set self switch "A" = ON'),
        (123, ["D", 1], 'set self switch "D" = OFF'),
        (211, [0], "change transparency ON"),
        (211, [1], "change transparency OFF"),
        (211, [2], "change transparency 2"),
        (134, [0], "change save access enable"),
        (135, [1], "change menu access disable"),
        (136, [0], "change encounter enable"),
        (137, [1], "change formation access disable"),
        (103, [2924, 2], "input number variable=2924 digits=2"),
        (104, [407, 1], "select item variable=407 type=regular_item"),
        (104, [407, 9], "select item variable=407 type=9"),
        (129, [2, 0, False], "change party member actor=2 operation=add initialize=false"),
        (129, [2, 1, True], "change party member actor=2 operation=remove initialize=true"),
        (203, [0, 0, 7, 12, 0], "set event location character=0 designation=direct x=7 y=12 direction=retain"),
        (203, [-1, 2, 3, 0, 4], "set event location character=-1 designation=exchange x=3 y=0 direction=left"),
        (204, [6, 5, 4, False], "scroll map direction=right distance=5 speed=4 wait=false"),
        (233, [17, 12], "rotate picture 17 speed=12"),
        (283, ["battlebg1", ""], 'change battle background floor="battlebg1" wall=""'),
        (303, [1, 8], "name input actor=1 max=8"),
        (320, [36, "an apple"], 'change name actor=36 name="an apple"'),
        (322, [1, "!$P_Undies", 0, "Face", 3, ""],
         'change actor images actor=1 character="!$P_Undies" character_index=0 face="Face" face_index=3 battler=""'),
        (352, [], "open save screen"), (353, [], "game over"), (354, [], "return to title"),
    )

    def test_the_words(self):
        for code, params, line in self.CASES:
            with self.subTest(line):
                self.assertEqual(forms.say(code, params), line)
                read = forms.unsay(line)
                self.assertEqual((read[0], read[2]), (code, ""))
                self.assertTrue(same_json(read[1], params))
                self.assertEqual(forms.unsay(line + ' @{"k":1}')[2], ' @{"k":1}')

    def test_odd_shapes_are_none(self):
        for code, params in ((125, [2, 0, 1]), (125, [0, 2, 1]), (125, [0, 1, -1]), (125, [0, 0]), (125, [0, 0, 1.5]),
                             (126, [-1, 0, 0, 1]), (126, [1, 0, 0]), (126, [1, 0, 0, 1, False]), (127, [1, 0, 0, 1]),
                             (127, [1, 0, 0, 1, 0]), (128, [1, 0, 0, 1, None]), (301, [0, 1, 0, 0]), (301, [2, 5, True, True]),
                             (301, [3, 0, True, True]), (301, [0, -1, True, True]), (301, [0, 1, True]),
                             (123, ["A", 2]), (123, [1, 0]), (123, ["A"]), (211, []), (134, [0, 0]), (134, ["0"]),
                             (103, [1]), (103, [-1, 2]), (104, [1.5, 1]), (129, [2, 0]), (129, [2, 0, 1]),
                             (203, [0, 7, 12, 0]), (204, [6, 5, 4, 0]), (233, [17]), (283, ["a"]), (283, [1, "a"]),
                             (303, [1]), (303, ["1", 8]), (303, [1, -8]), (320, ["x", 1]), (320, [1, 2]), (322, [1, "a", 0, "b", 0]), (352, [0]), (353, None), (354, [[]])):
            with self.subTest(code=code, params=params):
                self.assertIsNone(forms.say(code, params))

    def test_unsay_refuses_what_is_not_a_form(self):
        for line in ("change gold", "change gold += ", "change gold *= 5", "change gold += variable", "change gold += variable -1",
                     "change items += 5", "change items 1 += 5 include_equipment=true", "change weapons 1 += 5",
                     "change weapons 1 += 5 include_equipment=1", "battle", "battle troop=1", "battle troop=1 can_escape=true",
                     "battle random_encounter", 'set self switch A = ON', 'set self switch "A" = on', "change transparency",
                     "change transparency on", "change save access", "change save access yes", "input number variable=1",
                     "change party member actor=1 operation=swap initialize=true", "game over now", "open save screen x"):
            with self.subTest(line):
                read = forms.unsay(line)
                self.assertTrue(read is None or read[2] != "", read)

    def test_say_then_unsay_is_exact_over_many_shapes(self):
        ints = (-1, 0, 1, 2)
        for a, b, c, d in itertools.product(ints, repeat=4):
            for code, params in ((125, [a, b, c]), (126, [d, a, b, c]), (127, [d, a, b, c, bool(d)]),
                                 (301, [a, b, bool(c), bool(d)]), (203, [a, b, c, d, a]), (204, [a, b, c, bool(d)])):
                line = forms.say(code, params)
                if line is not None:
                    self.assertTrue(same_json(forms.unsay(line)[1], params), (params, line))


class BattleBlockTests(unittest.TestCase):
    def test_a_battle_with_branches_reads_back_and_one_without_is_a_single_line(self):
        records = [{"code": 301, "indent": 0, "parameters": [0, 3, True, True]},
                   {"code": 601, "indent": 0, "parameters": []},
                   {"code": 121, "indent": 1, "parameters": [1, 1, 0]}, {"code": 0, "indent": 1, "parameters": []},
                   {"code": 602, "indent": 0, "parameters": []}, {"code": 0, "indent": 1, "parameters": []},
                   {"code": 603, "indent": 0, "parameters": []}, {"code": 0, "indent": 1, "parameters": []},
                   {"code": 604, "indent": 0, "parameters": []},
                   {"code": 301, "indent": 0, "parameters": [0, 4, False, False]}, END]
        out = printer.print_commands(blocks.lift(from_file(*records)))
        self.assertEqual(out, ["battle troop=3 can_escape=true can_lose=true", "if win", "  set switch 1 = ON", "if escape",
                               "if lose", "end battle", "battle troop=4 can_escape=false can_lose=false"])
        self.assertTrue(same_json(read_commands(out), records), out)


class TextHeadPrintedTests(unittest.TestCase):
    def lines(self, *records):
        out = printer.print_commands(blocks.lift(from_file(*records)))
        self.assertTrue(same_json(read_commands(out), list(records)), out)
        return out

    def test_comment_and_script_print_every_line_as_text(self):
        out = self.lines({"code": 108, "indent": 0, "parameters": ["first"]},
                         {"code": 408, "indent": 0, "parameters": ["second | with pipe "]},
                         {"code": 355, "indent": 0, "parameters": ["var x = 1;"], "note": 1},
                         {"code": 655, "indent": 0, "parameters": ["  if (x) y();"]},
                         {"code": 655, "indent": 0, "parameters": [""]},
                         {"code": 355, "indent": 0, "parameters": [""]}, END)
        self.assertEqual(out, ["comment", "  |first|", "  |second | with pipe |", 'script @{"note":1}', "  |var x = 1;|",
                               "  |  if (x) y();|", "  ||", "script", "  ||"])

    def test_a_line_that_cannot_be_text_keeps_the_raw_head(self):
        out = self.lines({"code": 108, "indent": 0, "parameters": ["a"]},
                         {"code": 408, "indent": 0, "parameters": ["two\nlines"]}, END)
        self.assertEqual(out[0], 'raw 108 ["a"]')
        self.assertTrue(out[1].startswith("  raw 408 "))
        out = self.lines({"code": 355, "indent": 0, "parameters": ["tab\there"]},
                         {"code": 655, "indent": 0, "parameters": ["b"]}, END)
        self.assertEqual(out, ['raw 355 ["tab\\there"]', "  |b|"])
        for params in ([], ["a", "b"], [5]):
            out = self.lines({"code": 108, "indent": 0, "parameters": params}, END)
            self.assertEqual(out[0], "raw 108 " + printer._json(params))

    def test_a_loop_with_break_label_jump_and_wait(self):
        out = self.lines({"code": 112, "indent": 0, "parameters": []},
                         {"code": 118, "indent": 1, "parameters": ["L"]},
                         {"code": 230, "indent": 1, "parameters": [25]},
                         {"code": 113, "indent": 1, "parameters": []},
                         {"code": 119, "indent": 1, "parameters": ["L"]},
                         {"code": 117, "indent": 1, "parameters": [3]}, {"code": 0, "indent": 1, "parameters": []},
                         {"code": 413, "indent": 0, "parameters": []}, END)
        self.assertEqual(out, ["loop", '  label "L"', "  wait 25", "  break loop", '  jump to label "L"',
                               "  call common event 3", "end loop"])


class BranchPrintedTests(unittest.TestCase):
    def lines(self, *records):
        out = printer.print_commands(blocks.lift(from_file(*records)))
        self.assertTrue(same_json(read_commands(out), list(records)), out)
        return out

    def test_a_branch_with_else_and_a_nested_branch(self):
        out = self.lines(
            {"code": 111, "indent": 0, "parameters": [0, 71, 1]},
            {"code": 111, "indent": 1, "parameters": [1, 4, 0, 10, 1]},
            {"code": 121, "indent": 2, "parameters": [2, 2, 0]}, {"code": 0, "indent": 2, "parameters": []},
            {"code": 412, "indent": 1, "parameters": []},
            {"code": 0, "indent": 1, "parameters": []},
            {"code": 411, "indent": 0, "parameters": []},
            {"code": 111, "indent": 1, "parameters": [12, "x"]},
            {"code": 0, "indent": 2, "parameters": []},
            {"code": 412, "indent": 1, "parameters": []},
            {"code": 0, "indent": 1, "parameters": []},
            {"code": 412, "indent": 0, "parameters": []}, END)
        self.assertEqual(out, ["if switch 71 is OFF", "  if variable 4 >= 10", "    set switch 2 = ON", "  end if",
                               "else", '  if script "x"', "  end if", "end if"])

    def test_a_kind_without_words_keeps_its_block_and_a_raw_opener(self):
        out = self.lines({"code": 111, "indent": 0, "parameters": [4, 1, 0]},
                         {"code": 121, "indent": 1, "parameters": [1, 1, 0]}, {"code": 0, "indent": 1, "parameters": []},
                         {"code": 412, "indent": 0, "parameters": []}, END)
        self.assertEqual(out, ["raw 111 [4, 1, 0]", "  set switch 1 = ON", "end if"])


class PrintedTests(unittest.TestCase):
    def test_a_list_prints_friendly_and_reads_back(self):
        records = [{"code": 121, "indent": 0, "parameters": [1, 2, 0]},
                   {"code": 122, "indent": 0, "parameters": [3, 3, 0, 4, "a @{\"x\":1}"], "note": "n"},
                   {"code": 122, "indent": 0, "parameters": [3, 3, 9, 0, 1]},
                   END]
        out = printer.print_commands(blocks.lift(from_file(*records)))
        self.assertEqual(out, ["set switch 1..2 = ON",
                               'set variable 3 = script "a @{\\"x\\":1}" @{"note":"n"}',
                               "raw 122 [3, 3, 9, 0, 1]"])
        self.assertTrue(same_json(read_commands(out), records))

    def test_inside_blocks_and_with_odd_key_order_in_the_file(self):
        records = [{"code": 111, "indent": 0, "parameters": [0, 1, 0]},
                   {"code": 121, "indent": 1, "parameters": [1, 1, 0]}, {"code": 0, "indent": 1, "parameters": []},
                   {"code": 412, "indent": 0, "parameters": []}, END]
        out = printer.print_commands(blocks.lift(from_file(*records)))
        self.assertEqual(out, ["if switch 1 is ON", "  set switch 1 = ON", "end if"])
        self.assertTrue(same_json(read_commands(out), records))
        odd = [{"code": 121, "parameters": [1, 1, 0], "indent": 0}, END]
        self.assertEqual(printer.print_commands(blocks.lift(from_file(*odd)))[0], "raw list")


if __name__ == "__main__":
    unittest.main()
