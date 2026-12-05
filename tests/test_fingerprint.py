import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import printer  # noqa: E402
from rpg_story_adjuster.fingerprint import PREFIX, lists_fingerprint  # noqa: E402
from rpg_story_adjuster.parser import ParseError, parse_text  # noqa: E402
from tests import corpus  # noqa: E402
from tests.test_cli import run  # noqa: E402

HEADER = "#! rpg-story-text 1"
SHA = "sha256:" + "0123456789abcdef" * 4


class FingerprintTests(unittest.TestCase):
    def setUp(self):
        self.map = corpus.project_data()["Map001.json"]

    def test_it_is_a_sha256_and_the_same_every_time(self):
        first = lists_fingerprint("Map001.json", self.map)
        self.assertRegex(first, r"^sha256:[0-9a-f]{64}$")
        self.assertEqual(first, lists_fingerprint("Map001.json", copy.deepcopy(self.map)))

    def test_a_change_in_a_command_list_changes_it(self):
        before = lists_fingerprint("Map001.json", self.map)
        changed = copy.deepcopy(self.map)
        for event in changed["events"]:
            if event:
                for page in event["pages"]:
                    for command in page["list"]:
                        if command["code"] == 121:
                            command["parameters"][0] += 1
        self.assertNotEqual(before, lists_fingerprint("Map001.json", changed))

    def test_a_change_the_text_cannot_edit_does_not(self):
        before = lists_fingerprint("Map001.json", self.map)
        changed = copy.deepcopy(self.map)
        changed["data"] = [1, 2, 3]                                  # the tiles
        changed["displayName"] = "Another name"
        first = next(e for e in changed["events"] if e)
        first["x"] = 99
        first["name"] = "Renamed"
        first["pages"][0]["conditions"]["switch1Id"] = 77            # a page condition
        self.assertEqual(before, lists_fingerprint("Map001.json", changed))

    def test_the_place_of_a_list_counts_not_only_its_content(self):
        a = {"events": [None, {"id": 1, "pages": [{"list": [{"code": 0, "indent": 0, "parameters": []}]}, {"list": []}]}]}
        b = {"events": [None, {"id": 1, "pages": [{"list": []}, {"list": [{"code": 0, "indent": 0, "parameters": []}]}]}]}
        self.assertNotEqual(lists_fingerprint("Map001.json", a), lists_fingerprint("Map001.json", b))

    def test_other_files_and_odd_values_do_not_crash(self):
        self.assertTrue(lists_fingerprint("Actors.json", [None]).startswith(PREFIX))
        self.assertTrue(lists_fingerprint("Map001.json", {"events": "nope"}).startswith(PREFIX))
        deep = [{"code": 0, "parameters": []}]
        for _ in range(5000):
            deep = [deep]
        value = {"events": [None, {"id": 1, "pages": [{"list": deep}]}]}
        result = lists_fingerprint("Map001.json", value)
        self.assertTrue(result is None or result.startswith(PREFIX))


class BaseLineTests(unittest.TestCase):
    def test_the_printer_writes_the_base_as_the_second_line_and_the_parser_reads_it(self):
        for name, value in corpus.project_data().items():
            text = printer.print_file(name, value)
            self.assertEqual(text.split("\n")[1], "#! base " + lists_fingerprint(name, value))
            self.assertEqual(parse_text(text).base, lists_fingerprint(name, value))

    def test_a_text_for_one_event_carries_the_base_of_the_whole_file(self):
        value = corpus.project_data()["Map001.json"]
        whole = parse_text(printer.print_file("Map001.json", value)).base
        part = printer.print_file("Map001.json", value, event=1)
        self.assertEqual(parse_text(part).base, whole)

    def test_without_a_base_line_the_text_reads_with_no_base(self):
        text = f'{HEADER}\nfile "Map001.json"\nend file\n'
        self.assertIsNone(parse_text(text).base)

    def test_a_damaged_base_line_is_refused_at_line_2(self):
        for bad in ("#! base", "#! base ", "#! base sha256:abc", "#! base " + SHA.upper().replace("SHA256", "sha256"),
                    "#! base md5:" + "0" * 32, "#! base " + SHA + " ", "#! base " + SHA + "0", "#! base  " + SHA):
            with self.subTest(bad):
                with self.assertRaises(ParseError) as caught:
                    parse_text(f'{HEADER}\n{bad}\nfile "Map001.json"\nend file\n')
                self.assertEqual((caught.exception.line, caught.exception.column), (2, 1))
                self.assertIn("base line is damaged", caught.exception.message)

    def test_a_hand_written_comment_that_starts_like_the_base_line_is_the_one_exception(self):
        with self.assertRaises(ParseError) as caught:
            parse_text(f'{HEADER}\n#! base notes\nfile "Map001.json"\nend file\n')
        self.assertEqual(caught.exception.line, 2)
        # any other comment on line 2, or the same words further down, are still comments
        for text in (f'{HEADER}\n# base notes\nfile "Map001.json"\nend file\n',
                     f'{HEADER}\n#! baseline\nfile "Map001.json"\nend file\n',
                     f'{HEADER}\nfile "Map001.json"\n#! base notes\nend file\n'):
            self.assertIsNone(parse_text(text).base)

    def test_a_good_base_line_with_crlf_and_a_note_after_it(self):
        text = f'{HEADER}\r\n#! base {SHA}\r\n# my note\r\nfile "Map001.json"\r\nend file\r\n'
        self.assertEqual(parse_text(text).base, SHA)

    def test_a_base_line_anywhere_else_is_only_a_comment(self):
        text = f'{HEADER}\nfile "Map001.json"\n#! base {SHA}\nend file\n'
        self.assertIsNone(parse_text(text).base)


class CheckTextBaseTests(unittest.TestCase):
    def test_check_text_says_when_a_text_has_no_base_line(self):
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            good, bare = Path(tmp) / "Map001.rpgsa", Path(tmp) / "Map002.rpgsa"
            text = printer.print_file("Map001.json", corpus.project_data()["Map001.json"])
            good.write_bytes(text.encode("utf-8"))
            bare.write_bytes("\n".join(line for line in text.split("\n") if not line.startswith("#! base")).encode("utf-8"))
            code, out, err = run("check-text", str(good), str(bare))
        self.assertEqual(code, 0)
        lines = out.splitlines()
        self.assertNotIn("base", lines[0])
        self.assertIn("it has no `#! base` line, so it cannot be applied to a project", lines[1])


if __name__ == "__main__":
    unittest.main()
