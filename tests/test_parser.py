import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import blocks, parser, printer  # noqa: E402
from rpg_story_adjuster.parser import ParseError, parse_commands, parse_text  # noqa: E402
from rpg_story_adjuster.patch import same_json  # noqa: E402
from rpg_story_adjuster.walker import walk_files  # noqa: E402
from tests import corpus, families  # noqa: E402
from tests.test_blocks import from_file  # noqa: E402
from tests.test_printer import FamiliesTests  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden"
HEADER = "#! rpg-story-text 1"


def page(*lines, name="Map001.json", event='event 1 "EV001"'):
    """A whole text file with one event page that holds these lines."""
    return "\n".join([HEADER, f'file "{name}"', event, "  page 1", *["    " + line for line in lines], "  end page", "end event", "end file", ""])


def refused(test, text, line, column=None, words=None):
    """Assert that `text` is refused at `line` (and `column`), with a message holding `words`."""
    with test.assertRaises(ParseError) as caught:
        parse_text(text)
    error = caught.exception
    test.assertEqual(error.line, line, str(error))
    if column is not None:
        test.assertEqual(error.column, column, str(error))
    if words:
        test.assertIn(words, error.message)
    return error


def the_records(text):
    return parse_text(text).lists[0].records


class RoundTripTests(unittest.TestCase):
    """Gate R3: parse(print(x)) == x, for every list of the corpus and of the families sample."""

    def test_every_list_of_the_corpus_comes_back_exactly(self):
        data = corpus.project_data()
        checked = 0
        for name, value in data.items():
            parsed = parse_text(printer.print_file(name, value))
            wanted = [cl for cl in walk_files({name: value}).lists if cl.kind == "commands"]
            self.assertEqual(len(parsed.lists), len(wanted), name)
            self.assertEqual(parsed.name, name)
            for found, cl in zip(parsed.lists, wanted):
                original = value
                for step in cl.path:
                    original = original[step]
                self.assertTrue(same_json(found.records, original), (name, cl.path))
                checked += 1
        self.assertGreater(checked, 10)

    def test_the_golden_files_read_back(self):
        for name in ("Map001", "CommonEvents", "Troops"):
            with self.subTest(name):
                text = (GOLDEN / "corpus" / f"{name}.rpgsa").read_bytes().decode("utf-8")
                self.assertEqual(parse_text(text).name, name + ".json")

    def test_the_families_sample_comes_back_exactly(self):
        text = (GOLDEN / "families.rpgsa").read_bytes().decode("utf-8")
        records = the_records(text)
        self.assertTrue(same_json(records, families.commands()))
        self.assertEqual(printer.print_file("Map001.json", FamiliesTests.value()), text)

    def test_what_is_read_prints_as_the_same_text(self):
        for name, value in corpus.project_data().items():
            text = printer.print_file(name, value)
            lines = []
            for found in parse_text(text).lists:
                lines += printer.print_commands(blocks.lift(from_file(*found.records)), 0)
            for line in lines:
                self.assertIn(line.strip(), text)

    def test_an_unknown_command_with_a_negative_code_comes_back(self):
        records = [{"code": -1, "indent": 0, "parameters": []}, {"code": 0, "indent": 0, "parameters": []}]
        lines = printer.print_commands(blocks.lift(from_file(*records)), 0)
        self.assertEqual(lines, ["raw -1 []"])
        self.assertTrue(same_json(parse_commands(lines), records))

    def test_headings_names_and_pages(self):
        data = {"events": [None, {"id": 1, "name": "A \"q\" é", "pages": [{"list": families.commands()[:3] + [
            {"code": 0, "indent": 0, "parameters": []}]}, {"list": [{"code": 0, "indent": 0, "parameters": []}]}]}]}
        parsed = parse_text(printer.print_file("Map002.json", data))
        self.assertEqual([(p.owner, p.owner_id, p.owner_name, p.page) for p in parsed.lists],
                         [("event", 1, 'A "q" é', 1), ("event", 1, 'A "q" é', 2)])
        self.assertEqual(parsed.lists[1].records, [{"code": 0, "indent": 0, "parameters": []}])


class FreedomsTests(unittest.TestCase):
    """What the parser allows besides the exact text: the documented freedoms, and nothing more."""

    BODY = ["show text face=\"\" index=0 background=window position=bottom speaker=\"\"", "  |Hello|",
            "set switch 5 = ON", "wait 30"]

    def test_blank_lines_comments_and_any_indentation(self):
        plain = the_records(page(*self.BODY))
        messy = page("", "   # a note for me", *[("\t" if i % 2 else "      ") + line for i, line in enumerate(self.BODY)],
                     "", "#another")
        self.assertTrue(same_json(the_records(messy), plain))

    def test_crlf_line_ends(self):
        plain = the_records(page(*self.BODY))
        crlf = page(*self.BODY).replace("\n", "\r\n")
        self.assertTrue(same_json(the_records(crlf), plain))

    def test_spaces_after_the_last_pipe_of_a_text_line_but_not_before_it(self):
        self.assertEqual(the_records(page("comment", "  |a |  ", "  |b  |"))[0]["parameters"], ["a "])
        records = the_records(page("comment", "  |a |  ", "  |b  |"))
        self.assertEqual(records[1]["parameters"], ["b  "])

    def test_a_text_line_may_hold_pipes_hashes_and_words_that_look_like_commands(self):
        records = the_records(page("script", "  |# not a comment|", "  |end page|", "  |a | b|", "  ||"))
        self.assertEqual([r["parameters"] for r in records[:4]], [["# not a comment"], ["end page"], ["a | b"], [""]])

    def test_indentation_inside_a_text_line_is_the_text(self):
        records = the_records(page("script", "  |    indented code|"))
        self.assertEqual(records[0]["parameters"], ["    indented code"])

    def test_the_indent_of_every_record_comes_from_the_structure(self):
        records = the_records(page("if switch 1 is ON", "if switch 2 is ON", "wait 1", "end if", "else", "wait 2", "end if"))
        self.assertEqual([(r["code"], r["indent"]) for r in records],
                         [(111, 0), (111, 1), (230, 2), (0, 2), (412, 1), (0, 1), (411, 0), (230, 1), (0, 1),
                          (412, 0), (0, 0)])


class BadInputTests(unittest.TestCase):
    """A table of texts the printer could not have written: each is refused, with the line and the column."""

    def test_the_header(self):
        refused(self, "", 1, 1, "not a story text")
        refused(self, "file \"Map001.json\"\n", 1, 1, "not a story text")
        refused(self, "#! rpg-story-text 2\nfile \"Map001.json\"\n", 1, 1, "newer than this tool")
        refused(self, "#! rpg-story-text\nfile \"Map001.json\"\n", 1, 1, "not a story text")
        refused(self, "﻿" + HEADER + "\n", 1, 1, "byte order mark")
        refused(self, "\n" + HEADER + "\n", 1, 1, "not a story text")

    def test_the_structure_of_a_file(self):
        refused(self, HEADER + "\n", 1, None)                                       # ends before the file line
        refused(self, HEADER + "\nevent 1 \"x\"\n", 2, 1, "file")
        refused(self, HEADER + "\nfile Map001.json\n", 2, 6, "JSON string")
        refused(self, HEADER + "\nfile \"Map001.json\"\n", 2, None)                 # no end file
        refused(self, HEADER + '\nfile "Map001.json"\nevent 1 "x"\nend event\nend file\n', 3, 1, "no pages")
        refused(self, HEADER + '\nfile "Map001.json"\nevent 1 "x"\n  page 2\n  end page\n  page 1\n', 6, 3, "larger")
        refused(self, HEADER + '\nfile "Map001.json"\nevent 1 "x"\n  page 1\n  end page\n  page 1\n', 6, 3, "larger")
        refused(self, HEADER + '\nfile "Map001.json"\nevent 1 "x"\n  page 1\n', 4, 3, "never closed")
        refused(self, HEADER + '\nfile "Map001.json"\ntroop 1 "x"\n', 3, 1, "expected `event N")
        refused(self, HEADER + '\nfile "Troops.json"\nevent 1 "x"\n', 3, 1, "expected `troop N")
        refused(self, HEADER + '\nfile "Map001.json"\nevent 01 "x"\n', 3, 1, "expected")
        refused(self, HEADER + '\nfile "Map001.json"\nevent 1 "x" y\n', 3, 12, "nothing may follow")
        refused(self, HEADER + '\nfile "Map001.json"\nend file\nevent 1 "x"\n', 4, 1, "after `end file`")

    def test_the_same_event_twice_even_with_other_pages(self):
        one, two = '  page 1\n  end page\n', '  page 2\n  end page\n'
        head = HEADER + '\nfile "Map001.json"\n'
        refused(self, head + 'event 1 "a"\n' + one + 'end event\nevent 1 "b"\n' + one + 'end event\nend file\n', 7, 1, "twice")
        refused(self, head + 'event 1 "a"\n' + one + 'end event\nevent 1 "b"\n' + two + 'end event\nend file\n', 7, 1, "twice")
        refused(self, HEADER + '\nfile "Troops.json"\ntroop 1 "a"\n' + one + 'end troop\ntroop 1 "a"\n' + two
                + 'end troop\nend file\n', 7, 1, "twice")
        refused(self, HEADER + '\nfile "CommonEvents.json"\ncommon event 1 "a"\nend common event\n'
                'common event 1 "a"\nend common event\nend file\n', 5, 1, "twice")

    def test_a_common_event_has_no_pages(self):
        text = HEADER + '\nfile "CommonEvents.json"\ncommon event 3 "Heal"\n  wait 1\nend common event\nend file\n'
        found = parse_text(text).lists[0]
        self.assertEqual((found.owner, found.owner_id, found.page), ("common event", 3, None))
        refused(self, text.replace("end common event\n", ""), 3, 1, "never closed")

    def test_lines_the_tool_does_not_know(self):
        refused(self, page("dance"), 5, 5, "not a command the tool knows")
        refused(self, page("wait 30 now"), 5, 13, "unexpected text")
        refused(self, page("Wait 30"), 5, 5, "not a command")
        refused(self, page("wait 30 "), 5, 12, "spaces at the end")
        refused(self, page("\twait 30\t"), 5, 13, "spaces at the end")

    def test_a_friendly_line_must_be_exactly_what_the_printer_writes(self):
        refused(self, page("wait 05"), 5, 5, "not a command the tool knows")
        refused(self, page("set switch 5 = ON", "show text face=\"\" index=0 background=window position=bottom "
                           "speaker=\"\" "), 6, None, "spaces at the end")
        refused(self, page("wait +5"), 5, 5, "not a command")

    def test_raw_lines(self):
        refused(self, page("raw"), 5, 9, "after `raw`")
        refused(self, page("raw 9001"), 5, 9, "after `raw`")
        refused(self, page("raw 0 []"), 5, 9, "after `raw`")
        refused(self, page("raw 09 []"), 5, 9, "after `raw`")
        refused(self, page("raw 9001 [1,"), 5, None, "not valid JSON")
        refused(self, page("raw 9001 NaN"), 5, 14, "not valid JSON")
        refused(self, page('raw 9001 {"a": 1, "a": 2}'), 5, 14, "twice")
        refused(self, page("raw 9001 [] x"), 5, 17, "unexpected text")
        refused(self, page("raw 9001 [] @{}"), 5, 18, "empty")
        refused(self, page('raw 9001 [] @{"code": 1}'), 5, 18, "not an extra key")
        refused(self, page('raw 9001 [] @{"a": 1} x'), 5, 26, "nothing may follow")
        self.assertEqual(the_records(page('raw 9001 [1] @{"collapsed":true}'))[0],
                         {"code": 9001, "indent": 0, "parameters": [1], "collapsed": True})

    def test_numbers_that_cannot_be_written_again_are_refused(self):
        refused(self, page("raw 9001 [1e999]"), 5, 14, "not valid JSON")
        refused(self, page("raw 9001 [-1e999]"), 5, 14, "not valid JSON")
        self.assertEqual(the_records(page("raw 9001 [1e300, 2.5, 10]"))[0]["parameters"], [1e300, 2.5, 10])
        route = "set movement route character=-1 repeat=false skippable=false wait=true"
        for bad in ('raw {"code":99,"parameters":[NaN]}', 'raw {"code":99,"parameters":[1e999]}',
                    'raw {"code":99,"code":98}'):
            refused(self, page(route, "  " + bad, "end route"), 6, 7, "not a movement route command")

    def test_a_raw_line_for_something_that_has_words_is_refused_and_the_words_are_named(self):
        refused(self, page("raw 230 [30]"), 5, 5, "write it as `wait 30`")
        refused(self, page("raw 121 [1, 1, 0]"), 5, 5, "`set switch")
        refused(self, page("raw 111 [0, 1, 0]", "end if"), 5, 5, "write it as `if switch")
        refused(self, page("if switch 1 is ON", "raw 411 []", "end if"), 6, 5, "write it as `else`")
        refused(self, page("if switch 1 is ON", "raw 412 []"), 6, 5, "write it as `end if`")
        head = 'show choices ["A"] cancel=disallow default=0 position=right background=window'
        refused(self, page(head, 'raw 402 [0, "A"]', "end choices"), 6, 5, "write it as `when 0`")
        refused(self, page("show text face=\"\" index=0 background=window position=bottom speaker=\"\"",
                           'raw 401 ["Hello"]'), 6, 5, "write it as `|Hello|`")
        # what the words cannot say stays raw, and reads back
        self.assertEqual(the_records(page("raw 230 [-1]"))[0]["parameters"], [-1])
        self.assertEqual(the_records(page("if switch 1 is ON", "raw 411 [1]", "end if"))[2]["parameters"], [1])
        self.assertEqual(the_records(page(head, 'raw 402 [1, "A"]', "end choices"))[1]["parameters"], [1, "A"])

    def test_a_raw_line_cannot_stand_for_a_structure_the_text_has_words_for(self):
        refused(self, page("raw 412 []"), 5, 5, "not open here")
        refused(self, page("raw 411 []"), 5, 5, "not open here")
        refused(self, page("raw 401 [\"x\"]"), 5, 5, "continues another command")
        refused(self, page("wait 1", "raw 401 [\"x\"]"), 6, 5, "continues another command")
        refused(self, page("loop", "raw 411 []", "end loop"), 6, 5, "not open here")

    def test_text_lines(self):
        refused(self, page("|orphan|"), 5, 5, "right after the command")
        refused(self, page("wait 1", "  |x|"), 6, 7, "right after the command")
        refused(self, page("comment", "|no end"), 6, 12, "must end with a pipe")
        refused(self, page("comment", "|"), 6, 6, "must end with a pipe")
        refused(self, page("comment", "|a\tb|"), 6, 7, "control character")
        refused(self, page("comment", "|a b|"), 6, 7, "control character")
        refused(self, page("comment"), 5, 5, "needs its text")
        refused(self, page("comment", "wait 1"), 5, 5, "needs its text")
        refused(self, page("comment", "raw 408 [\"x\"]"), 5, 5, "needs its text")
        refused(self, page("if switch 1 is ON", "|x|", "end if"), 6, 5, "right after the command")

    def test_blocks_must_be_whole_and_in_order(self):
        refused(self, page("if switch 1 is ON"), 5, 5, "never closed")
        refused(self, page("loop", "wait 1"), 5, 5, "`end loop`")
        refused(self, page("end if"), 5, 5, "not open here")
        refused(self, page("loop", "end if"), 6, 5, "not open here")
        refused(self, page("if switch 1 is ON", "else", "else", "end if"), 7, 5, "out of order")
        refused(self, page("else"), 5, 5, "does not belong")
        refused(self, page("if switch 1 is ON", "end loop"), 6, 5, "not open here")
        refused(self, page("if switch 1 is ON", "if win", "end if"), 6, 5, "does not belong")
        refused(self, page("loop", "else", "end loop"), 6, 5, "does not belong")

    def test_a_command_cannot_come_before_the_first_part_of_a_block(self):
        head = 'show choices ["A"] cancel=disallow default=0 position=right background=window'
        for line in ("wait 1", "comment", "script", "raw 9001 []", "set movement route character=-1 repeat=false "
                     "skippable=false wait=true", "shop purchase_only=false", "if switch 1 is ON"):
            refused(self, page(head, line, "when 0", "end choices"), 6, 5, "cannot stand here")
        battle = "battle troop=1 can_escape=true can_lose=false"
        refused(self, page(battle, "wait 1", "if win", "if escape", "end battle"), 6, 5, "cannot stand here")
        refused(self, page(head, "when 0", "end choices", "end choices"), 8, 5, "not open here")
        self.assertTrue(the_records(page(head, "when 0", "wait 1", "end choices")))

    def test_thousands_of_digits_are_a_located_mistake(self):
        big = "9" * 5000
        refused(self, f"#! rpg-story-text {big}\n", 1, 1, "newer than this tool")
        refused(self, page(f"raw {big} []"), 5, 9, "far too many digits")
        refused(self, page(f"raw list\n  {big} 0 []\nend raw list"), 6, 3, "far too many digits")
        refused(self, page("raw 9001 [" + big + "]"), 5, 14, "not valid JSON")
        refused(self, page('show choices ["A"] cancel=disallow default=0 position=right background=window',
                           f"when {big}"), 6, 10, "far too many digits")
        refused(self, page("x").replace('event 1 "EV001"', f'event {big} "EV001"'), 3, 7, "far too many digits")

    def test_a_negative_command_number_is_a_raw_line(self):
        self.assertEqual(the_records(page("raw -1 []"))[0], {"code": -1, "indent": 0, "parameters": []})
        refused(self, page("raw -0 []"), 5, 9, "after `raw`")

    def test_choices(self):
        head = 'show choices ["A", "B"] cancel=disallow default=0 position=right background=window'
        good = [head, "when 0", "when 1", "end choices"]
        self.assertTrue(the_records(page(*good)))
        refused(self, page(head, "when 1", "when 0", "end choices"), 6, 10, "`when 0`")
        refused(self, page(head, "when 0", "end choices"), 7, 5, "not complete")
        refused(self, page(head, "when 0", "when 1", "when 2", "end choices"), 8, 10, "`when 2`")
        refused(self, page(head, "when 0", "when 01", "end choices"), 7, 5, "not a command")
        refused(self, page(head, "when cancel", "end choices"), 6, 5, "does not belong")
        refused(self, page("when 0"), 5, 5, "inside `show choices`")
        refused(self, page(head), 5, 5, "never closed")

    def test_movement_routes_and_shops(self):
        route = "set movement route character=-1 repeat=false skippable=false wait=true"
        self.assertEqual(len(the_records(page(route, "  move down", "end route"))), 3)
        refused(self, page(route, "  move down"), 5, 5, "never closed")
        refused(self, page(route, "  hop", "end route"), 6, 7, "not a movement route command")
        refused(self, page(route, '  raw {"code":2,"indent":null}', "end route"), 6, 7, "write: move left")
        refused(self, page(route, "  move down @indent=01", "end route"), 6, 7, "not a movement route command")
        refused(self, page("set movement route character=x", "end route"), 5, 5, "not a movement route heading")
        refused(self, page(route + " x", "end route"), 5, 76, "unexpected text")
        refused(self, page("shop purchase_only=false", "end shop"), 6, 5, "at least one item")
        refused(self, page("shop purchase_only=false", "  item 1 price=00", "end shop"), 6, 7, "not an item")
        refused(self, page("shop purchase_only=false", "  sword 1", "end shop"), 6, 7, "not an item")
        refused(self, page("shop purchase_only=maybe", "end shop"), 5, 5, "not a shop heading")
        refused(self, page("shop purchase_only=false", "  item 1"), 5, 5, "never closed")

    def test_a_raw_list_is_the_whole_page(self):
        good = ["raw list", "  111 0 [0, 1, 0]", "  0 1 []", "end raw list"]
        self.assertEqual(len(the_records(page(*good))), 2)
        refused(self, page("raw list", "  111 0 [0, 1, 0]"), 5, 5, "never closed")
        refused(self, page(*good, "wait 1"), 5, 5, "never closed")
        refused(self, page("wait 1", *good), 6, 5, "whole list")
        refused(self, page("raw list", "  111 0 [0, 1", "end raw list"), 6, 18, "not valid JSON")
        refused(self, page("raw list", "  7 [1]", "end raw list"), 6, 8, "nothing may follow")
        records = the_records(page("raw list", '  {"code":121,"parameters":[1],"indent":0}', "  5", '  "a b c"',
                                   "  -3 -1 [] @{\"x\":1}", "end raw list"))
        self.assertEqual(records, [{"code": 121, "parameters": [1], "indent": 0}, 5, "a b c",
                                   {"code": -3, "indent": -1, "parameters": [], "x": 1}])
        self.assertEqual(the_records(page("raw list", "end raw list")), [])

    def test_no_partial_result(self):
        """A mistake on the last page means no lists at all, not the pages before it."""
        text = HEADER + '\nfile "Map001.json"\nevent 1 "a"\n  page 1\n    wait 1\n  end page\n  page 2\n    dance\n' \
            '  end page\nend event\nend file\n'
        with self.assertRaises(ParseError) as caught:
            parse_text(text)
        self.assertEqual(caught.exception.line, 8)


class IndependenceTests(unittest.TestCase):
    def test_the_printer_and_the_parser_do_not_import_each_other(self):
        package = Path(parser.__file__).parent
        for module, other in (("parser.py", "printer"), ("printer.py", "parser")):
            imports = [line for line in (package / module).read_text(encoding="utf-8").splitlines()
                       if line.startswith(("import ", "from "))]
            self.assertFalse([line for line in imports if other in line], (module, imports))


class CharacterRuleTests(unittest.TestCase):
    """The parser and the printer must agree on which text can sit on a text line."""

    def test_a_sweep_of_characters(self):
        for code in list(range(0, 0x3000)) + [0xD800, 0xDFFF, 0xFEFF, 0x10FFFF]:
            ch = chr(code)
            if 0xD800 <= code <= 0xDFFF:
                continue            # a lone surrogate cannot be in a UTF-8 text at all
            printable = printer._is_text_line([f"a{ch}b"])
            try:
                parse_commands(["script", f"|a{ch}b|"])
                read = True
            except ParseError:
                read = False
            self.assertEqual(printable, read, hex(code))


if __name__ == "__main__":
    unittest.main()
