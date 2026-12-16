import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_window import editorstyle as es  # noqa: E402

GOLDEN = Path(__file__).resolve().parent / "golden"
FILES = sorted(GOLDEN.glob("corpus/*.rpgsa")) + [GOLDEN / "families.rpgsa"]


def pparts(line):
    return [(line[s.start:s.end], s.kind) for s in es.classify_preview(line)]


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

    def test_the_cached_tokenizer_gives_what_a_fresh_search_at_every_step_gives(self):
        def naive(text, start, end, t):
            spans, position = [], start
            patterns = (("string", es._STRING), ("argument", es._ARGUMENT), ("number", es._NUMBER),
                        ("operator", es._OPERATOR), ("word", t["words"]), ("identifier", es._IDENTIFIER))
            while position < end:
                best = None
                for kind, pattern in patterns:
                    found = pattern.search(text, position, end)
                    if found and found.end() > found.start() and (best is None or found.start() < best[0].start()):
                        best = (found, kind)
                if best is None:
                    break
                found, kind = best
                if kind == "identifier":
                    kind = "value" if found.group() in t["values"] else None
                if kind is not None:
                    spans.append(es.Span(found.start(), found.end(), kind))
                position = found.end()
            return spans
        t = es._tables()
        lines = [line for path in FILES for line in path.read_text(encoding="utf-8").splitlines()]
        lines += ['x "a b" -12 >= 3.5 variable is ON item=4 "unterminated', "é 😀 5 == x", "a" * 300 + " 1 2 3"]
        for line in lines:
            self.assertEqual(es._tokens(line, 0, len(line), t), naive(line, 0, len(line), t), line)

    def test_a_very_long_line_is_not_quadratic(self):
        import time
        line = "    raw 9001 [" + ", ".join(["0"] * 20000) + "]"
        started = time.perf_counter()
        es.classify(line)
        self.assertLess(time.perf_counter() - started, 2.0)

    def test_utf16_offsets(self):
        text = "|😀Hi \\C[2]x|"
        self.assertEqual(es.to_utf16(text, 5), 6)
        self.assertEqual(es.from_utf16(text, 6), 5)
        self.assertEqual(es.from_utf16(text, 1), 1)
        self.assertEqual(es.from_utf16(text, 99), len(text))
        self.assertEqual(es.to_utf16("abc", 2), 2)
        self.assertEqual(es.utf16_map(text), [es.to_utf16(text, i) for i in range(len(text) + 1)])

    def test_a_long_line_with_one_emoji_converts_in_one_pass(self):
        import time
        text = "😀" + " 0" * 20000
        started = time.perf_counter()
        offsets = es.utf16_map(text)
        self.assertLess(time.perf_counter() - started, 1.0)
        self.assertEqual(offsets[-1], len(text) + 1)

    def test_themes_have_every_kind(self):
        for table in es.THEMES.values():
            self.assertEqual(sorted(table), sorted(es.KINDS))

    def test_resolve_theme(self):
        self.assertEqual(es.resolve_theme("dark", False), "dark")
        self.assertEqual(es.resolve_theme("light", True), "light")
        self.assertEqual(es.resolve_theme("auto", True), "dark")
        self.assertEqual(es.resolve_theme("nonsense", False), "light")


class PreviewTests(unittest.TestCase):
    def test_added_and_removed_lines_and_their_commands(self):
        self.assertEqual(pparts("    + set switch 150 = OFF")[:2], [("+", "diff_added"), ("set switch", "command")])
        self.assertEqual(pparts("    - set switch 1 = ON")[0], ("-", "diff_removed"))
        self.assertEqual((es.diff_line_kind("    + x"), es.diff_line_kind("    - x"), es.diff_line_kind("      x"),
                          es.diff_line_kind("  + x"), es.diff_line_kind("+ x")), ("added", "removed", None, None, None))

    def test_a_changed_text_line_keeps_its_message_codes_coloured(self):
        self.assertEqual(pparts("    + |Hi \\C[2]x|")[:2], [("+", "diff_added"), ("|", "textbar")])
        self.assertIn(("\\C[2]", "code"), pparts("    + |Hi \\C[2]x|"))

    def test_headings_warnings_and_context(self):
        self.assertEqual(pparts("Map046.json · event 8 (Kelly) · page 5: 1 added, 0 removed")[0][1], "diff_heading")
        self.assertEqual(pparts("  Warning: this list is odd")[0][1], "warning")
        self.assertEqual(pparts("These texts cannot be applied:")[0][1], "warning")
        self.assertEqual(pparts("      call common event 8")[0], ("call common event", "flow"))
        self.assertEqual(es.classify_preview("This is a preview. Nothing in your project was changed."), [])
        self.assertEqual(es.classify_preview("    ... and 5 more lines"), [])

    def test_the_real_preview_of_a_text_change_is_coloured_as_expected(self):
        from rpg_story_window import viewmodel
        from tests.fixtures import project_data, write_project
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data", project_data())
            loaded = viewmodel.load(folder)
            map_node = next(n for n in loaded.tree if n.title == "Map001.json")
            page = next(p for p in map_node.children[0].children if p.title == "page 1")
            text = viewmodel.page_text(loaded, page)
            edited = text.text.replace("variable 4 >= 10", "variable 4 >= 11")
            self.assertNotEqual(edited, text.text)
            preview = viewmodel.preview_text_change(folder, text.file, edited)
            kinds = [es.diff_line_kind(line) for line in preview.lines]
            self.assertIn("added", kinds)
            self.assertIn("removed", kinds)
            headings = [line for line in preview.lines if es.classify_preview(line)
                        and es.classify_preview(line)[0].kind == "diff_heading"]
            self.assertEqual(len(headings), 1, preview.lines)
            for line in preview.lines:                             # every span lies inside its line
                for span in es.classify_preview(line):
                    self.assertTrue(0 <= span.start < span.end <= len(line), line)

    def test_scrollbars_are_styled_in_both_themes_and_the_handle_differs_from_the_track(self):
        for theme in es.THEMES:
            track, handle, hover = es.SCROLLBAR[theme]
            self.assertEqual(len({track, handle, hover}), 3)
            css = es.scrollbar_css(theme)
            for part in ("QScrollBar:vertical", "QScrollBar:horizontal", "QScrollBar::handle:vertical", handle, track):
                self.assertIn(part, css)
            self.assertNotIn("None", css)

    def test_the_tints_and_gutter_exist_for_both_themes(self):
        for theme in es.THEMES:
            self.assertEqual(sorted(es.DIFF_TINT[theme]), ["added", "removed"])
            self.assertEqual(len(es.GUTTER[theme]), 2)


class WordMarkTests(unittest.TestCase):
    @staticmethod
    def shown(lines):
        return {i: [lines[i][a:b] for a, b in spans] for i, spans in es.word_marks(lines).items()}

    def test_the_changed_word_is_marked_on_both_lines(self):
        lines = ["    - if variable 4 >= 10", "    + if variable 4 >= 11", "        wait 3"]
        self.assertEqual(self.shown(lines), {0: ["10"], 1: ["11"]})

    def test_an_insertion_marks_only_the_added_part(self):
        lines = ["    - show text \"Hello\"", "    + show text \"Hello there\""]
        self.assertEqual(self.shown(lines), {1: [" there"]})

    def test_runs_are_paired_one_to_one_in_order(self):
        lines = ["    - set switch 1 on", "    - set switch 2 on", "    + set switch 1 off", "    + set switch 2 off"]
        self.assertEqual(self.shown(lines), {0: ["on"], 1: ["on"], 2: ["off"], 3: ["off"]})

    def test_lines_with_little_in_common_are_left_to_the_line_tint(self):
        lines = ["    - wait 30", "    + show text \"Something else entirely\""]
        self.assertEqual(es.word_marks(lines), {})

    def test_unpaired_and_context_lines_have_no_marks(self):
        self.assertEqual(es.word_marks(["    - wait 3", "        wait 4", "    + wait 5"]), {})
        self.assertEqual(es.word_marks(["    + wait 3", "    - wait 4"]), {})
        self.assertEqual(es.word_marks(["Map001.json: 1 added, 0 removed", "    + wait 3"]), {})

    def test_a_very_long_line_is_not_compared(self):
        long = "wait " + "x " * 1500
        self.assertEqual(es.word_marks(["    - " + long, "    + " + long + "y"]), {})

    def test_repetitive_long_lines_are_bounded(self):
        import time
        text = "show text " + "a " * 900
        lines = []
        for k in range(15):
            lines += [f"    - {text}{k}"]
        for k in range(15):
            lines += [f"    + {text}x{k}"]
        lines = [l for pair in zip(lines[:15], lines[15:]) for l in pair]   # alternate, as a changed run would not
        started = time.perf_counter()
        es.word_marks(lines)
        self.assertLess(time.perf_counter() - started, 1.0)

    def test_the_work_budget_is_shared_by_a_whole_preview(self):
        line = "show text " + " ".join(["word"] * 100)          # about 200 words and spaces: over the cap
        short = "set switch 1 on " + "a " * 30                  # about 70 tokens each: 4,900 per pair
        lines = []
        for k in range(60):
            lines += [f"    - {short}{k}", f"    + {short}{k}x"]
        self.assertEqual(es.word_marks(["    - " + line, "    + " + line + "!"]), {})
        marked = es.word_marks(lines)
        self.assertTrue(marked and len(marked) < 120)           # the first pairs are marked, the budget runs out later

    def test_the_marks_stay_inside_the_line_and_never_touch_the_prefix(self):
        lines = ["    - text \"caf\u00e9 \U0001F600 one\"", "    + text \"caf\u00e9 \U0001F600 two\""]
        for index, spans in es.word_marks(lines).items():
            for start, end in spans:
                self.assertTrue(6 <= start < end <= len(lines[index]))
        self.assertEqual(self.shown(lines), {0: ["one"], 1: ["two"]})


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

    def test_a_flag_inside_the_note_is_not_a_flag(self):
        line = '    battle troop=21 can_escape=false can_lose=false @{"note":"prefix can_lose=true suffix"}'
        self.assertEqual(es.next_indent([line]), 4)
        self.assertEqual(es.next_indent([line.replace("can_lose=false", "can_lose=true")]), 6)

    def test_enter_with_an_emoji_before_the_cursor_cuts_at_the_right_character(self):
        above = ["  if switch 1 is ON"]
        before = '    else @{"note":"😀'                                      # the text up to the cursor
        placed, indent = es.enter(above, before)
        self.assertEqual((placed, indent), ('  else @{"note":"😀', 4))

    def test_blank_line_keeps_its_indent(self):
        self.assertEqual(es.enter(["  page 1"], "    "), ("    ", 4))


if __name__ == "__main__":
    unittest.main()
