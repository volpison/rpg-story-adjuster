import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_window import editorstyle as es  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden"
FILES = sorted(GOLDEN.glob("corpus/*.rpgsa")) + [GOLDEN / "families.rpgsa"]


def parts(line):
    return [(line[s.start:s.end], s.kind) for s in es.classify(line)]


class ClassifyTests(unittest.TestCase):
    def test_a_command_line(self):
        self.assertEqual(parts("    set switch 5 = OFF"),
                         [("set switch", "command"), ("5", "number"), ("=", "operator"), ("OFF", "value")])

    def test_blocks_words_and_arguments(self):
        self.assertEqual(parts("  if variable 4 >= 10")[:2], [("if", "block"), ("variable", "word")])
        kinds = dict(parts("    battle troop=1 can_escape=true"))
        self.assertEqual((kinds["troop"], kinds["can_escape"], kinds["true"]), ("argument", "argument", "value"))

    def test_text_line_with_message_codes(self):
        self.assertEqual(parts("      |Hi \\C[2]road\\C[0]. |"),
                         [("|", "textbar"), ("Hi ", "text"), ("\\C[2]", "code"), ("road", "text"),
                          ("\\C[0]", "code"), (". ", "text"), ("|", "textbar")])

    def test_a_text_line_that_looks_like_a_command_is_still_text(self):
        self.assertEqual(parts("    |if this were code|")[1], ("if this were code", "text"))

    def test_headers_comments_extras_and_strings(self):
        self.assertEqual(parts("#! base sha256:ab"), [("#! base sha256:ab", "header")])
        self.assertEqual(parts("  # a note"), [("# a note", "comment")])
        self.assertEqual(parts('    raw 9001 [1, "x y"] @{"collapsed":true}')[-2:],
                         [('"x y"', "string"), ('@{"collapsed":true}', "extras")])

    def test_unfinished_and_odd_lines_never_fail(self):
        for line in ("", "   ", "|", "|abc", '"unfinished', "@{", "\\", "end", "if", "é ü 日本"):
            es.classify(line)

    def test_every_golden_line_has_ordered_spans_inside_the_line(self):
        for path in FILES:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                end = 0
                for span in es.classify(line):
                    self.assertGreaterEqual(span.start, end, (path.name, number))
                    self.assertGreater(span.end, span.start)
                    self.assertLessEqual(span.end, len(line))
                    self.assertIn(span.kind, es.KINDS)
                    end = span.end

    def test_every_golden_line_starts_with_a_coloured_word_or_is_text(self):
        for path in FILES:
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if not line.strip() or line.lstrip()[0] in "#|{[0123456789-\"":   # text, or the body of a raw list
                    continue
                first = es.classify(line)[0]
                self.assertEqual(first.start, es.indent_of(line), (path.name, number, line))
                self.assertIn(first.kind, ("heading", "block", "flow", "command", "raw", "number"), (path.name, number, line))

    def test_themes_have_every_kind(self):
        for table in es.THEMES.values():
            self.assertEqual(sorted(table), sorted(es.KINDS))

    def test_resolve_theme(self):
        self.assertEqual(es.resolve_theme("dark", False), "dark")
        self.assertEqual(es.resolve_theme("light", True), "light")
        self.assertEqual(es.resolve_theme("auto", True), "dark")
        self.assertEqual(es.resolve_theme("nonsense", False), "light")


class IndentTests(unittest.TestCase):
    def test_text_command_lists_cover_the_printed_text_lines(self):
        for path in FILES:
            owner = None
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if line.strip().startswith("|"):
                    self.assertIsNotNone(owner, (path.name, number))
                else:
                    owner = line if es._is_text_command(line) else None

    def test_typing_the_golden_files_line_by_line_gives_their_indentation(self):
        """Pressing Enter after each canonical line and typing the next one's words lands on its canonical indent."""
        checked = 0
        for path in FILES:
            lines = path.read_text(encoding="utf-8").splitlines()
            for i in range(len(lines) - 1):
                last, following = lines[i], lines[i + 1]
                if not last.strip() or last.lstrip()[0] in "#|" or following.strip().startswith(("|", "#")):
                    continue
                raw = [x for x in (last.lstrip(), following.lstrip()) if x.startswith("raw ") and not x.startswith("raw list")]
                if raw:
                    continue                    # raw commands and their continuation lines: left to the person
                _, indent = es.enter(lines[:i], last)
                typed = " " * indent + following.lstrip()
                placed, _ = es.enter(lines[:i + 1], typed)
                self.assertEqual(placed, following, (path.name, i + 2))
                checked += 1
        self.assertGreater(checked, 300)

    def test_closers_and_dividers_go_back_to_their_opener(self):
        above = ["  page 1", "    if variable 4 >= 10", "      wait 3", "      if switch 1 is ON", "        wait 1",
                 "      end if"]
        self.assertEqual(es.closer_indent(above, "        else"), 4)         # the outer `if`: the inner one is closed
        self.assertEqual(es.closer_indent(above[:5], "        else"), 6)
        self.assertEqual(es.closer_indent(above, "      end if"), 4)
        self.assertIsNone(es.closer_indent(above, "      wait 5"))
        self.assertIsNone(es.closer_indent([], "end if"))

    def test_text_lines_and_conditional_battle(self):
        self.assertEqual(es.next_indent(["    show text a b"]), 6)
        self.assertEqual(es.next_indent(["      |one|"]), 6)
        self.assertEqual(es.next_indent(["    battle troop=1 can_escape=true can_lose=false"]), 6)
        self.assertEqual(es.next_indent(["    battle troop=1 can_escape=false can_lose=false"]), 4)
        self.assertEqual(es.next_indent(['file "Map001.json"']), 0)
        self.assertEqual(es.next_indent(["#! rpg-story-text 1"]), 0)

    def test_tab_and_shift_tab(self):
        self.assertEqual([es.tab_stop(c) for c in (0, 1, 2, 3)], [2, 1, 2, 1])
        self.assertEqual((es.dedent_amount("    x"), es.dedent_amount("  x"), es.dedent_amount(" x"),
                          es.dedent_amount("   x"), es.dedent_amount("x")), (2, 2, 1, 1, 0))

    def test_blank_line_keeps_its_indent(self):
        self.assertEqual(es.enter(["  page 1"], "    "), ("    ", 4))


if __name__ == "__main__":
    unittest.main()
