import unittest

from rpg_story_adjuster import textsearch as ts

TEXT = (
    '#! rpg-story-text 1\n'
    'file "Map001.json"\n'
    'event 3 "Elsie Shop"\n'
    '  page 1\n'
    '    show text face="" index=0 background=window position=bottom speaker="Elsie"\n'
    '      |Hello Elsie, \\c[4]Elsie\\c[0] is here.|\n'
    '      |elsieville|\n'
    '    comment\n'
    '      |ask Elsie|\n'
    '  end page\n'
    '  page 2\n'
    '    set switch 3 = ON\n'
    '  end page\n'
    'end event\n'
    'end file\n')


class FindTests(unittest.TestCase):
    def test_only_text_lines_by_default_with_their_place(self):
        found = ts.find({"Map001.json": TEXT}, "elsie")
        self.assertEqual([(m.line, m.where) for m in found.matches],
                         [(6, 'event 3 "Elsie Shop" \u00b7 page 1')] * 2 + [(7, 'event 3 "Elsie Shop" \u00b7 page 1'),
                                                                          (9, 'event 3 "Elsie Shop" \u00b7 page 1')])
        self.assertEqual((found.total, found.files, found.truncated), (4, 1, False))

    def test_a_match_knows_the_number_of_its_event_and_page(self):
        found = ts.find({"Map001.json": TEXT}, "ask").matches[0]
        self.assertEqual((found.owner, found.page), (3, 1))
        common = 'file "CommonEvents.json"\ncommon event 7 "A"\n  comment\n    |ask|\nend common event\nend file\n'
        found = ts.find({"CommonEvents.json": common}, "ask").matches[0]
        self.assertEqual((found.owner, found.page), (7, 0))

    def test_slots_follow_the_tree_rows_that_merge_owners_with_the_same_number_and_name(self):
        def event(number, name, pages):
            body = "".join(f"  page {p}\n    |go|\n  end page\n" for p in range(1, pages + 1))
            return f'event {number} "{name}"\n{body}end event\n'
        text = 'file "Map001.json"\n' + event(4, "X", 1) + event(5, "A", 2) + event(5, "A", 1) + event(5, "B", 1) + "end file\n"
        found = ts.find({"Map001.json": text}, "go").matches
        self.assertEqual([(m.owner, m.page, m.owner_slot, m.page_slot) for m in found],
                         [(4, 1, 0, 0), (5, 1, 1, 0), (5, 2, 1, 1), (5, 1, 1, 2), (5, 1, 2, 0)])

    def test_never_inside_the_bars_or_the_heading_lines(self):
        for needle in ("|", "page", "file", "Shop"):
            self.assertEqual(ts.find({"Map001.json": TEXT}, needle).total, 0, needle)

    def test_everywhere_adds_names_but_not_headings_or_the_header(self):
        found = ts.find({"Map001.json": TEXT}, "elsie", everywhere=True)
        self.assertEqual(found.total, 5)                                  # + speaker="Elsie"
        self.assertEqual(ts.find({"Map001.json": TEXT}, "rpg-story", everywhere=True).total, 0)
        self.assertEqual(ts.find({"Map001.json": TEXT}, "Map001", everywhere=True).total, 0)

    def test_match_case_and_whole_word(self):
        texts = {"Map001.json": TEXT}
        self.assertEqual(ts.find(texts, "Elsie", match_case=True).total, 3)
        self.assertEqual(ts.find(texts, "Elsie", whole_word=True).total, 3)      # elsieville is not the word
        self.assertEqual(ts.find(texts, "Elsie", match_case=True, whole_word=True).total, 3)
        self.assertEqual(ts.find(texts, "c[4]").total, 1)                        # nothing in a needle is a pattern

    def test_whole_word_holds_at_both_ends_even_for_a_needle_with_punctuation(self):
        texts = {"A.json": "      |hero! hero!ine xhero! hero!|"}
        found = ts.find(texts, "hero!", whole_word=True)
        self.assertEqual(len(found.matches), 2)
        self.assertEqual(ts.find(texts, "hero!").total, 4)

    def test_an_empty_needle_is_refused_and_the_list_stops_at_the_limit(self):
        with self.assertRaises(ValueError):
            ts.find({"Map001.json": TEXT}, "")
        lots = {"A.json": "\n".join("      |x x x x|" for _ in range(ts.LIMIT))}
        found = ts.find(lots, "x")
        self.assertEqual((len(found.matches), found.total, found.truncated), (ts.LIMIT, ts.LIMIT * 4, True))


class ReplaceTests(unittest.TestCase):
    def test_replaces_every_match_and_only_in_the_files_that_have_one(self):
        other = 'file "B.json"\n  |nothing here|\n'
        changed = ts.replace({"Map001.json": TEXT, "B.json": other}, "Elsie", "Bob", match_case=True)
        self.assertEqual(list(changed), ["Map001.json"])
        lines = changed["Map001.json"].split("\n")
        self.assertEqual(lines[5], "      |Hello Bob, \\c[4]Bob\\c[0] is here.|")
        self.assertEqual(lines[4], TEXT.split("\n")[4])                   # the speaker is left alone
        self.assertEqual(lines[6], "      |elsieville|")                  # (match case)

    def test_the_replacement_is_taken_as_typed(self):
        changed = ts.replace({"Map001.json": TEXT}, "ask", "\\c[2]ask\\1 \\g")
        self.assertIn("|\\c[2]ask\\1 \\g Elsie|", changed["Map001.json"])

    def test_unticked_places_are_left_and_a_longer_replacement_keeps_the_others_right(self):
        texts = {"Map001.json": TEXT}
        first = ts.find(texts, "Elsie").matches[0]
        changed = ts.replace(texts, "Elsie", "Elizabeth the Great", skip={first.key})
        line = changed["Map001.json"].split("\n")[5]
        self.assertEqual(line, "      |Hello Elsie, \\c[4]Elizabeth the Great\\c[0] is here.|")
        self.assertEqual(ts.replace(texts, "Elsie", "x", skip={m.key for m in ts.find(texts, "Elsie").matches}), {})

    def test_an_empty_replacement_removes_the_word_and_a_line_break_is_refused(self):
        changed = ts.replace({"Map001.json": TEXT}, " is here", "")
        self.assertIn("\\c[0].|", changed["Map001.json"])
        for bad in ("a\nb", "a\rb"):
            with self.assertRaises(ValueError):
                ts.replace({"Map001.json": TEXT}, "Elsie", bad)

    def test_line_ends_and_the_rest_of_the_text_stay_as_they_were(self):
        changed = ts.replace({"Map001.json": TEXT}, "Elsie", "Bob")["Map001.json"]
        self.assertEqual(changed.count("\n"), TEXT.count("\n"))
        self.assertTrue(changed.endswith("end file\n"))


class FindBoxTests(unittest.TestCase):
    T = "Elsie met elsie. Elsieville, Elsie"

    def test_occurrences_cover_the_whole_text_and_follow_the_options(self):
        self.assertEqual(len(ts.occurrences(self.T, "elsie")), 4)
        self.assertEqual(len(ts.occurrences(self.T, "elsie", match_case=True)), 1)
        self.assertEqual(len(ts.occurrences(self.T, "elsie", whole_word=True)), 3)
        self.assertEqual(ts.occurrences(self.T, ""), [])
        self.assertEqual(ts.occurrences("a.b a.b", "a.b"), [(0, 3), (4, 7)])      # nothing in the word is a pattern

    def test_forward_goes_to_the_next_place_and_wraps(self):
        first = ts.step(self.T, "elsie", 0, 0)
        self.assertEqual((first.span, first.number, first.total), ((0, 5), 1, 4))
        second = ts.step(self.T, "elsie", 0, 5)                 # the first one is selected: the next one
        self.assertEqual((second.span, second.number), ((10, 15), 2))
        last = ts.step(self.T, "elsie", 29, 34)
        self.assertEqual((last.span, last.number), ((0, 5), 1))

    def test_backwards_goes_to_the_previous_place_and_wraps(self):
        before = ts.step(self.T, "elsie", 10, 15, backwards=True)
        self.assertEqual((before.span, before.number), ((0, 5), 1))
        wrapped = ts.step(self.T, "elsie", 0, 5, backwards=True)
        self.assertEqual((wrapped.span, wrapped.number), ((29, 34), 4))
        from_cursor = ts.step(self.T, "elsie", 12, 12, backwards=True)     # a cursor inside a place: the one before it
        self.assertEqual(from_cursor.span, (0, 5))

    def test_typing_keeps_the_place_that_is_already_selected(self):
        kept = ts.step(self.T, "elsie", 10, 15, stay=True)
        self.assertEqual((kept.span, kept.number), ((10, 15), 2))
        moved = ts.step(self.T, "elsie", 11, 11, stay=True)       # the cursor is past its start: the next one
        self.assertEqual(moved.span, (17, 22))
        wrapped = ts.step(self.T, "elsie", 30, 30, stay=True)
        self.assertEqual(wrapped.span, (0, 5))

    def test_position_counts_without_going_anywhere(self):
        self.assertEqual(ts.position(self.T, "elsie", 10, 15), ts.Step(None, 2, 4))
        self.assertEqual(ts.position(self.T, "elsie", 11, 11), ts.Step(None, 0, 4))      # a cursor, no place selected
        self.assertEqual(ts.position("", "elsie", 0, 0), ts.Step(None, 0, 0))          # the text was emptied

    def test_nothing_found(self):
        self.assertEqual(ts.step(self.T, "zzz", 0, 0), ts.Step(None, 0, 0))
        self.assertEqual(ts.step(self.T, "", 0, 0), ts.Step(None, 0, 0))


if __name__ == "__main__":
    unittest.main()
