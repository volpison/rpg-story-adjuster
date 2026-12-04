import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import blocks, printer, shops  # noqa: E402
from rpg_story_adjuster.patch import same_json  # noqa: E402
from rpg_story_adjuster.parser import parse_commands as read_commands  # noqa: E402
from tests.test_blocks import from_file  # noqa: E402

END = {"code": 0, "indent": 0, "parameters": []}


def lines_of(*records):
    out = printer.print_commands(blocks.lift(from_file(*records, END)))
    assert same_json(read_commands(out), [*records, END]), out
    return out


class GoodTests(unittest.TestCase):
    def test_the_lines(self):
        for good, line in (([0, 41, 0, 0], "item 41"), ([1, 3, 1, 500], "weapon 3 price=500"),
                           ([2, 4, 1, 0], "armor 4 price=0"), ([0, 0, 0, 0], "item 0")):
            with self.subTest(line):
                self.assertEqual(shops.say_good(good), line)
                self.assertEqual(shops.unsay_good(line), good)

    def test_what_a_line_cannot_say_exactly_is_none(self):
        for good in ([3, 1, 0, 0], [0, -1, 0, 0], [0, 1, 0, 5], [0, 1, 2, 0], [0, 1, 1, -1], [0, 1, 0], [0, 1, 0, 0, 0],
                     [0.0, 1, 0, 0], [True, 1, 0, 0], ["item", 1, 0, 0], None, "x"):
            with self.subTest(good=good):
                self.assertIsNone(shops.say_good(good))

    def test_unsay_refuses_what_is_not_an_item_line(self):
        for line in ("", "item", "item 01", "item 1 price", "item 1 price=", "item 1 price=01", "item 1 price=-1", "item 1  price=2",
                     "Item 1", "gold 5", "item 1 price=2 x", "weapon 1.5"):
            with self.subTest(line):
                self.assertIsNone(shops.unsay_good(line))


class ShopTests(unittest.TestCase):
    def test_a_shop_prints_every_item_in_one_block_and_the_605_lines_are_rebuilt(self):
        out = lines_of({"code": 302, "indent": 0, "parameters": [0, 41, 0, 0, False]},
                       {"code": 605, "indent": 0, "parameters": [1, 3, 1, 500]},
                       {"code": 605, "indent": 0, "parameters": [2, 4, 0, 0]})
        self.assertEqual(out, ["shop purchase_only=false", "  item 41", "  weapon 3 price=500", "  armor 4", "end shop"])

    def test_one_item_purchase_only_extras_and_nesting(self):
        records = [{"code": 111, "indent": 0, "parameters": [0, 1, 0]},
                   {"code": 302, "indent": 1, "parameters": [0, 7, 1, 40, True], "collapsed": True},
                   {"code": 0, "indent": 1, "parameters": []}, {"code": 412, "indent": 0, "parameters": []}]
        out = lines_of(*records)
        self.assertEqual(out, ["if switch 1 is ON", '  shop purchase_only=true @{"collapsed":true}', "    item 7 price=40",
                               "  end shop", "end if"])

    def test_what_cannot_be_rebuilt_exactly_stays_raw_with_its_lines(self):
        cases = {
            "a type outside the three": [[3, 1, 0, 0, False], [0, 2, 0, 0]],
            "a standard price that is not 0": [[0, 1, 0, 5, False], [0, 2, 0, 0]],
            "a later item that cannot be said": [[0, 1, 0, 0, False], [0, 2, 0, 9]],
            "purchase only that is not a boolean": [[0, 1, 0, 0, 1], [0, 2, 0, 0]],
            "too few parameters": [[0, 1, 0, 0], [0, 2, 0, 0]],
        }
        for name, (head, good) in cases.items():
            with self.subTest(name):
                out = lines_of({"code": 302, "indent": 0, "parameters": head}, {"code": 605, "indent": 0, "parameters": good})
                self.assertTrue(out[0].startswith("raw 302 "), out)
                self.assertTrue(out[1].startswith("  raw 605 "), out)

    def test_a_missing_or_odd_continuation_makes_the_whole_thing_raw(self):
        out = lines_of({"code": 302, "indent": 0, "parameters": [0, 1, 0, 0, False]},
                       {"code": 605, "indent": 0, "parameters": "x"})
        self.assertTrue(out[0].startswith("raw 302 "))


if __name__ == "__main__":
    unittest.main()
