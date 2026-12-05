import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import blocks, printer  # noqa: E402
from rpg_story_adjuster.fingerprint import lists_fingerprint  # noqa: E402
from rpg_story_adjuster.patch import same_json  # noqa: E402
from rpg_story_adjuster.walker import walk_files  # noqa: E402
from tests import corpus, families  # noqa: E402
from rpg_story_adjuster.parser import parse_commands as read_commands  # noqa: E402
from tests.test_blocks import from_file  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden" / "corpus"
END = {"code": 0, "indent": 0, "parameters": []}


def lines_of(*records, depth=0):
    return printer.print_commands(blocks.lift(from_file(*records)), depth)


def cmd(code, indent, params, **extra):
    d = {"code": code, "indent": indent, "parameters": params}
    d.update(extra)
    return d


class GoldenTests(unittest.TestCase):
    """The printed corpus, file by file. To accept a deliberate change: UPDATE_GOLDEN=1 python -m unittest
    tests.test_printer, then read the diff of tests/golden before committing it."""

    def test_each_file_prints_as_its_golden_text(self):
        data = corpus.project_data()
        for name in ("Map001.json", "CommonEvents.json", "Troops.json"):
            with self.subTest(name):
                path = GOLDEN / (name[:-5] + ".rpgsa")
                text = printer.print_file(name, data[name])
                if os.environ.get("UPDATE_GOLDEN"):
                    path.write_bytes(text.encode("utf-8"))
                self.assertEqual(text, path.read_bytes().decode("utf-8"))

    def test_the_text_is_deterministic(self):
        data = corpus.project_data()
        self.assertEqual(printer.print_file("Map001.json", data["Map001.json"]),
                         printer.print_file("Map001.json", corpus.project_data()["Map001.json"]))

    def test_the_text_is_utf8_with_lf_line_ends_and_no_tabs(self):
        for name, value in corpus.project_data().items():
            text = printer.print_file(name, value)
            self.assertTrue(text.startswith("#! rpg-story-text 1\n#! base sha256:"))
            self.assertEqual(text.split("\n")[2][:5], "file ")
            self.assertTrue(text.endswith("end file\n"))
            self.assertNotIn("\r", text)
            self.assertNotIn("\t", text)
            text.encode("utf-8")


class FamiliesTests(unittest.TestCase):
    """Every kind of command the printer has words for, in one list: tests/golden/families.rpgsa."""

    @staticmethod
    def value():
        return {"events": [None, {"id": 1, "name": "Every kind of command", "pages": [{"list": families.commands()}]}]}

    def test_the_text_of_every_family_is_the_golden_file(self):
        text = printer.print_file("Map001.json", self.value())
        path = GOLDEN.parent / "families.rpgsa"
        if os.environ.get("UPDATE_GOLDEN"):
            path.write_bytes(text.encode("utf-8"))
        self.assertEqual(text, path.read_bytes().decode("utf-8"))

    def test_it_reads_back_exactly_and_only_the_unknown_command_is_raw(self):
        records = families.commands()
        out = printer.print_commands(blocks.lift(from_file_records(records)))
        self.assertTrue(same_json(read_commands(out), records))
        self.assertEqual([line.strip() for line in out if line.strip().startswith("raw ")],
                         ['raw 9001 [1, "unknown"] @{"collapsed":true}'])

    def test_every_command_with_words_is_in_it(self):
        from rpg_story_adjuster import forms
        have = {r["code"] for r in families.commands()}
        for code in (*forms._SAY, 205, 108, 355, 301, 112, 113, 118, 119, 105, 357):
            self.assertIn(code, have, code)


def from_file_records(records):
    return from_file(*records)


class RoundTripTests(unittest.TestCase):
    """The parser reads back what the printer writes: nothing the printer writes may lose anything."""

    def test_every_list_of_the_corpus_comes_back_exactly(self):
        data = corpus.project_data()
        checked = 0
        for cl in walk_files(data).lists:
            if cl.kind != "commands":
                continue
            value = data[cl.file]
            for step in cl.path:
                value = value[step]
            with self.subTest(cl.label):
                self.assertTrue(same_json(read_commands(printer.print_commands(blocks.lift(cl.records))), value))
            checked += 1
        self.assertEqual(checked, 16)

    def test_the_depth_only_indents(self):
        records = [cmd(121, 0, [1, 1, 0]), END]
        flat = lines_of(*records)
        deep = lines_of(*records, depth=3)
        self.assertEqual(deep, ["      " + line for line in flat])
        self.assertTrue(same_json(read_commands(deep), records))


class TextLineTests(unittest.TestCase):
    def text(self, *lines, code=101, head=None):
        head = head or cmd(code, 0, ["", 0, 0, 2, ""])
        cont = {101: 401, 105: 405, 108: 408, 355: 655, 357: 657}[code]
        return [head] + [cmd(cont, 0, [line]) for line in lines] + [END]

    def test_a_line_keeps_everything_between_its_pipes(self):
        lines = ["Hello, traveller. ", " indented", r"The \C[2]road\C[0] is \V[3] long", "a | b | c", "",
                 "if switch 5", "end if", "|", "# not a comment", "raw 5 []", "  "]
        out = lines_of(*self.text(*lines))
        self.assertEqual(out[1:], ["  |" + line + "|" for line in lines])
        self.assertTrue(same_json(read_commands(out), self.text(*lines)))

    def test_every_text_family_has_text_lines(self):
        for code, head in ((101, None), (105, cmd(105, 0, [2, False])), (108, cmd(108, 0, ["a"])),
                           (355, cmd(355, 0, ["x"])), (357, cmd(357, 0, ["P", "C", "L", {}]))):
            with self.subTest(code=code):
                records = self.text("one ", "two", code=code, head=head)
                out = lines_of(*records)
                if code in (108, 355):                      # the head's own line is the first text line
                    self.assertEqual(out, [{108: "comment", 355: "script"}[code], "  |a|" if code == 108 else "  |x|",
                                           "  |one |", "  |two|"])
                else:
                    self.assertEqual(out[1:], ["  |one |", "  |two|"])
                self.assertTrue(same_json(read_commands(out), records))

    def test_a_line_that_a_line_cannot_hold_becomes_a_raw_line(self):
        for bad in ("two\nlines", "tab\there", "bell\x07", "carriage\r", "sep arator", "para graph",
                    "next\x85line", "lone\ud800surrogate"):
            with self.subTest(bad=bad):
                records = self.text("fine", bad)
                out = lines_of(*records)
                self.assertEqual(out[1], "  |fine|")
                self.assertTrue(out[2].startswith("  raw 401 ["), out[2])
                self.assertNotIn(bad, "\n".join(out))
                "\n".join(out).encode("utf-8")
                self.assertTrue(same_json(read_commands(out), records))

    def test_a_continuation_that_is_not_one_string_is_a_raw_line(self):
        for params in ([], ["a", "b"], [5], [None], "text"):
            with self.subTest(params=params):
                records = [cmd(101, 0, ["", 0, 0, 2, ""]), cmd(401, 0, params), END]
                out = lines_of(*records)
                self.assertTrue(out[1].startswith("  raw 401 "), out[1])
                self.assertTrue(same_json(read_commands(out), records))

    def test_other_continuation_lines_are_raw_lines(self):
        records = [cmd(302, 0, [0, 1, 0, 5, False]), cmd(605, 0, [0, 2, 0, 0]), END]      # a standard price that is not 0
        self.assertEqual(lines_of(*records), ["raw 302 [0, 1, 0, 5, false]", "  raw 605 [0, 2, 0, 0]"])


class BlockWordTests(unittest.TestCase):
    def test_choices_say_when_only_if_the_answer_is_the_choice(self):
        good = [cmd(102, 0, [["a", "b"], -1, 0, 2, 0]), cmd(402, 0, [0, "a"]), cmd(0, 1, []),
                cmd(402, 0, [1, "b"]), cmd(0, 1, []), cmd(404, 0, []), END]
        self.assertEqual(lines_of(*good)[1:], ["when 0", "when 1", "end choices"])
        for name, change in (("another text", lambda r: r[1].update(parameters=[0, "x"])),
                             ("another index", lambda r: r[3].update(parameters=[0, "b"])),
                             ("an index that is not a number", lambda r: r[1].update(parameters=["0", "a"])),
                             ("an index past the choices", lambda r: r[3].update(parameters=[2, "b"])),
                             ("too few parameters", lambda r: r[1].update(parameters=[0]))):
            with self.subTest(name):
                records = [dict(r, parameters=list(r["parameters"])) for r in good]
                change(records)
                out = lines_of(*records)
                self.assertTrue(any(line.startswith("raw 402 ") for line in out), out)
                self.assertTrue(same_json(read_commands(out), records))

    def test_sections_and_closers_with_parameters_are_raw_lines(self):
        records = [cmd(111, 0, [0, 1, 0]), cmd(0, 1, []), cmd(411, 0, [7]), cmd(0, 1, []), cmd(412, 0, [9]), END]
        out = lines_of(*records)
        self.assertEqual(out, ["if switch 1 is ON", "raw 411 [7]", "raw 412 [9]"])
        self.assertTrue(same_json(read_commands(out), records))

    def test_extra_keys_follow_after_an_at_sign(self):
        records = [cmd(111, 0, [0, 1, 0], collapsed=True), cmd(0, 1, []), cmd(411, 0, [], collapsed=True),
                   cmd(0, 1, []), cmd(412, 0, []), cmd(121, 0, [1, 1, 0], note="é", z={"a": [1]}), END]
        out = lines_of(*records)
        self.assertEqual(out, ['if switch 1 is ON @{"collapsed":true}', 'else @{"collapsed":true}', "end if",
                               'set switch 1 = ON @{"note":"é","z":{"a":[1]}}'])
        self.assertTrue(same_json(read_commands(out), records))

    def test_a_block_with_an_empty_body_and_a_choice_block_without_choices(self):
        records = [cmd(112, 0, []), cmd(0, 1, []), cmd(413, 0, []), cmd(102, 0, [[], -1, 0, 2, 0]), cmd(404, 0, []), END]
        out = lines_of(*records)
        self.assertEqual(out, ["loop", "end loop", "show choices [] cancel=disallow default=0 position=right background=window", "end choices"])
        self.assertTrue(same_json(read_commands(out), records))


class RawListTests(unittest.TestCase):
    def test_what_the_lines_cannot_say_exactly_makes_the_list_a_raw_list(self):
        cases = {
            "an unknown command at an indent the structure does not give": [cmd(9001, 3, [1]), END],
            "no parameters key": [{"code": 121, "indent": 0}, END],
            "no parameters key on a block": [{"code": 112, "indent": 0}, cmd(0, 1, []), cmd(413, 0, []), END],
            "no parameters key on an end": [cmd(112, 0, []), cmd(0, 1, []), {"code": 413, "indent": 0}, END],
            "no parameters key on a section": [cmd(111, 0, [0, 1, 0]), cmd(0, 1, []), {"code": 411, "indent": 0},
                                               cmd(0, 1, []), cmd(412, 0, []), END],
            "another key order": [{"code": 121, "parameters": [1, 1, 0], "indent": 0}, END],
            "an unknown command with another key order": [{"code": 9001, "parameters": [], "indent": 0}, END],
            "an explicit null for the parameters": [cmd(121, 0, None), END],
            "a continuation line without parameters": [cmd(108, 0, ["a"]), {"code": 408, "indent": 0}, END],
        }
        for name, records in cases.items():
            with self.subTest(name):
                out = lines_of(*records)
                self.assertEqual(out[0], "raw list")
                self.assertEqual(out[-1], "end raw list")
                self.assertTrue(same_json(read_commands(out), records), out)

    def test_a_record_with_a_standard_prefix_is_a_numbered_line_and_any_other_a_json_object(self):
        out = lines_of({"code": 121, "parameters": [1], "indent": 0}, cmd(9, 0, [], x=1), END)
        self.assertEqual(out, ["raw list", '  {"code":121,"parameters":[1],"indent":0}', '  9 0 [] @{"x":1}',
                               "  0 0 []", "end raw list"])


class SkippedEntryTests(unittest.TestCase):
    """The walker skips what is not a command; the printer must not lose it."""

    def printed_list(self, entries):
        value = {"events": [None, {"id": 1, "name": "e", "pages": [{"list": entries}]}]}
        text = printer.print_file("Map001.json", value)
        body = text.split("\n")[5:-4]            # between "page 1" and "end page" (header, base, file, event, page)
        return value, body

    def test_a_command_without_parameters_makes_a_raw_list_of_the_files_entries(self):
        entries = [{"code": 121, "indent": 0}, dict(END)]
        _, body = self.printed_list(entries)
        self.assertEqual(body[0], "    raw list")
        self.assertTrue(same_json(read_commands([line.strip() for line in body]), entries))

    def test_entries_that_are_not_commands_come_back_too(self):
        entries = [None, 5, "x", [1, 2], {"code": "a"}, {"code": 121, "indent": 0, "parameters": "no"}, dict(END)]
        _, body = self.printed_list(entries)
        self.assertEqual(body[0], "    raw list")
        self.assertTrue(same_json(read_commands(body), entries))


class AnswerTypeTests(unittest.TestCase):
    def test_when_n_needs_the_same_json_type(self):
        for answer in ([0, True], [0, 1.0], [0, "1"]):
            with self.subTest(answer=answer):
                records = [cmd(102, 0, [[1], -1, 0, 2, 0]), cmd(402, 0, answer), cmd(0, 1, []),
                           cmd(404, 0, []), END]
                out = lines_of(*records)
                self.assertEqual(out[1], "raw 402 " + printer._json(answer))
                self.assertTrue(same_json(read_commands(out), records))

    def test_the_same_nested_choice_value_is_still_when_n(self):
        records = [cmd(102, 0, [[{"a": 1, "b": 2}], -1, 0, 2, 0]), cmd(402, 0, [0, {"a": 1, "b": 2}]),
                   cmd(0, 1, []), cmd(404, 0, []), END]
        self.assertEqual(lines_of(*records)[1], "when 0")
        swapped = [records[0], cmd(402, 0, [0, {"b": 2, "a": 1}])] + records[2:]
        self.assertTrue(lines_of(*swapped)[1].startswith("raw 402 "))
        self.assertTrue(same_json(read_commands(lines_of(*swapped)), swapped))


class JsonTests(unittest.TestCase):
    def test_values_are_json_with_accents_as_they_are(self):
        out = lines_of(cmd(9001, 0, ["é ☃ \"q\" \\ /", {"a": [1, 2.5, None, True, False], "b": {}}, -0.0, 1e300]), END)
        self.assertEqual(out, ['raw 9001 ["é ☃ \\"q\\" \\\\ /", {"a": [1, 2.5, null, true, false], "b": {}}, -0.0, 1e+300]'])

    def test_a_line_separator_is_escaped_and_a_lone_surrogate_is_escaped_for_utf8(self):
        out = lines_of(cmd(9001, 0, ["a b", "c d", "e\u0085f"]), END)
        self.assertEqual(out, ['raw 9001 ["a\\u2028b", "c\\u2029d", "e\\u0085f"]'])
        out = lines_of(cmd(9001, 0, ["ok é", "bad\ud800"]), END)
        out[0].encode("utf-8")
        self.assertIn("\\ud800", out[0])
        self.assertTrue(same_json(read_commands(out), [cmd(9001, 0, ["ok é", "bad\ud800"]), END]))


class FileTests(unittest.TestCase):
    def test_a_map_prints_events_and_pages_with_their_ids_and_names(self):
        value = {"events": [None,
                            {"id": 1, "name": "A \"quoted\" é", "pages": [{"list": [dict(END)]}, {"list": [dict(END)]}]},
                            None,
                            {"id": 3, "name": "", "pages": [{"list": [cmd(121, 0, [1, 1, 0]), dict(END)]}]}]}
        text = printer.print_file("Map007.json", value)
        self.assertEqual(text, "\n".join([
            "#! rpg-story-text 1", "#! base " + lists_fingerprint("Map007.json", value), 'file "Map007.json"',
            'event 1 "A \\"quoted\\" é"', "  page 1", "  end page", "  page 2", "  end page", "end event",
            'event 3 ""', "  page 1", "    set switch 1 = ON", "  end page", "end event", "end file", ""]))

    def test_an_event_without_an_id_is_named_by_its_position(self):
        value = {"events": [None, {"name": "x", "pages": [{"list": [dict(END)]}]}]}
        self.assertIn('event 1 "x"', printer.print_file("Map001.json", value))

    def test_a_file_without_event_lists_prints_only_its_header(self):
        self.assertEqual(printer.print_file("Map001.json", {"events": []}),
                         "#! rpg-story-text 1\n#! base " + lists_fingerprint("Map001.json", {"events": []})
                         + '\nfile "Map001.json"\nend file\n')


if __name__ == "__main__":
    unittest.main()
