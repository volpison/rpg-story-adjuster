import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import explore  # noqa: E402
from rpg_story_adjuster.project import MapName, ProjectError  # noqa: E402
from rpg_story_window import viewmodel  # noqa: E402
from tests.fixtures import command, project_data, write_project  # noqa: E402


class TempFolderCheckTests(unittest.TestCase):
    def test_a_game_folder_that_cannot_be_found_refuses_instead_of_passing(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ProjectError) as caught:
                viewmodel.refuse_temp_inside(Path(tmp) / "gone")
        self.assertIn("Open the project again", str(caught.exception))


class ViewModelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = write_project(Path(self.tmp.name) / "data", project_data())
        self.loaded = viewmodel.load(self.folder)

    def page(self, title="page 1"):
        map_node = next(n for n in self.loaded.tree if n.title == "Map001.json")
        return next(p for p in map_node.children[0].children if p.title == title)

    def test_load_and_the_tree(self):
        self.assertEqual([n.title for n in self.loaded.tree], ["CommonEvents.json", "Map001.json", "Troops.json"])
        self.assertEqual((self.loaded.empty, self.loaded.problems), (False, ()))

    def test_a_missing_folder_is_a_plain_error(self):
        with self.assertRaises(ProjectError):
            viewmodel.load(Path(self.tmp.name) / "nowhere")

    def test_children_are_the_skeleton_or_the_commands_of_a_page(self):
        map_node = next(n for n in self.loaded.tree if n.title == "Map001.json")
        self.assertEqual(viewmodel.children(self.loaded, map_node), map_node.children)
        commands = viewmodel.children(self.loaded, self.page())
        self.assertEqual([n.title for n in commands], ["if variable 4 >= 10"])
        leaf = commands[0].children[0]
        self.assertEqual(viewmodel.children(self.loaded, leaf), ())

    def test_the_list_view_marks_the_records_and_the_lines_of_the_node(self):
        route = next(n for n in viewmodel.children(self.loaded, self.page())[0].children
                     if n.title.startswith("set movement route"))
        view = viewmodel.list_view(self.loaded, route)
        self.assertEqual((view.record_range, view.text_range), ((2, 5), (2, 6)))
        self.assertEqual(len(view.records), 8)                     # every record of the list, one JSON line each
        self.assertEqual(json.loads(view.records[2])["code"], 205)
        self.assertEqual(view.text[view.text_range[1] - 1].strip(), "end route")

    def test_a_page_marks_its_whole_list_and_a_file_has_no_list_view(self):
        view = viewmodel.list_view(self.loaded, self.page())
        self.assertEqual((view.record_range, view.text_range), ((0, 8), (0, len(view.text))))
        self.assertIsNone(viewmodel.list_view(self.loaded, self.loaded.tree[1]))

    def test_a_list_with_an_entry_that_is_no_command_shows_every_entry(self):
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][1]["list"] = [command(121, [1, 1, 0]), "oops", command(0, [])]
        folder = write_project(Path(self.tmp.name) / "odd", data)
        loaded = viewmodel.load(folder)
        page = next(p for p in next(n for n in loaded.tree if n.title == "Map001.json").children[0].children
                    if p.title == "page 2")
        (node,) = viewmodel.children(loaded, page)
        view = viewmodel.list_view(loaded, node)
        self.assertEqual((node.kind, len(view.records), view.record_range), (explore.RAW_LIST, 3, (0, 3)))
        self.assertEqual(view.records[1], '"oops"')

    def test_a_file_with_a_number_json_cannot_write_is_a_problem_not_a_crash(self):
        path = self.folder / "Map001.json"
        text = path.read_text(encoding="utf-8").replace('"code":205', '"code":205,"extra":1e400', 1)
        self.assertIn("1e400", text)
        path.write_text(text, encoding="utf-8")
        loaded = viewmodel.load(self.folder)
        self.assertNotIn("Map001.json", [n.title for n in loaded.tree])
        self.assertTrue(any("Map001.json" in p and "too large" in p for p in loaded.problems), loaded.problems)
        path.write_text(text.replace("1e400", "1e3"), encoding="utf-8")        # a finite number still works
        self.assertIn("Map001.json", [n.title for n in viewmodel.load(self.folder).tree])

    def test_find_uses_gives_a_row_per_use_in_the_words_of_scan(self):
        found = viewmodel.find_uses(self.loaded, "variable", 4)
        self.assertEqual(found.heading, "Variable 4 is named in 2 places, in 1 file.")
        self.assertEqual([u.group for u in found.uses], ["slot", "slot"])
        self.assertTrue(found.uses[0].text.startswith("Map001.json · event 1 (Innkeeper) · page 1 · command 1"))
        self.assertTrue(any(n.startswith("Looked at ") for n in found.notes))
        self.assertTrue(any(n.startswith("Not searched in this version") for n in found.notes))
        none = viewmodel.find_uses(self.loaded, "switch", 999)
        self.assertEqual((none.uses, none.heading), ((), "Switch 999 was not found in any place that was searched."))

    def test_every_use_that_scan_finds_can_be_located_and_lands_on_its_own_command(self):
        for kind, number in (("switch", 24), ("variable", 4), ("switch", 28)):
            for use in viewmodel.find_uses(self.loaded, kind, number).uses:
                route = viewmodel.locate(self.loaded, use.file, use.path)
                self.assertIsNotNone(route, use)
                node = self.loaded.tree[route[0]]
                for position in route[1:]:
                    kids = viewmodel.children(self.loaded, node)
                    node = kids[position]
                if use.group == "slot":
                    record = use.path[-1]
                    self.assertNotEqual(node.kind, explore.PAGE, use)          # a command, not the whole page
                    self.assertLessEqual(node.records[0], record, use)
                    self.assertLess(record, node.records[1], use)
                if use.group == "condition":
                    self.assertEqual(node.kind, explore.PAGE)

    def test_a_range_row_names_the_file_once_and_unread_files_are_in_the_notes(self):
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][1]["list"] = [command(121, [20, 30, 0]), command(0, [])]
        folder = write_project(Path(self.tmp.name) / "ranged", data)
        (folder / "Map002.json").write_text("{ not json", encoding="utf-8")
        loaded = viewmodel.load(folder)
        found = viewmodel.find_uses(loaded, "switch", 24)
        (row,) = [u for u in found.uses if u.group == "range"]
        self.assertEqual(row.text.count("Map001.json"), 1, row.text)
        self.assertTrue(any(n.startswith("Could not read: Map002.json") for n in found.notes), found.notes)

    def test_names_come_from_system_json_and_parse_pick_reads_the_number(self):
        (self.folder / "System.json").write_text(json.dumps({"switches": [None, "Door", " ", None, "Met"],
                                                              "variables": "broken"}), encoding="utf-8")
        loaded = viewmodel.load(self.folder)
        self.assertEqual(viewmodel.choices(loaded, "switch"), ("1  Door", "4  Met"))
        self.assertEqual(viewmodel.choices(loaded, "variable"), ())
        self.assertTrue(viewmodel.find_uses(loaded, "switch", 4).heading.startswith("Switch 4 (Met) "))
        for text, number in (("4  Met", 4), ("  12", 12), ("7x", 7), ("0", None), ("", None), ("Met", None),
                             ("\u00b2", None), ("9" * 5000, None)):
            self.assertEqual(viewmodel.parse_pick(text), number, text)

    def test_a_system_json_nested_too_deep_gives_no_names_instead_of_failing(self):
        (self.folder / "System.json").write_text("[" * 100000 + "]" * 100000, encoding="utf-8")
        self.assertEqual(viewmodel.choices(viewmodel.load(self.folder), "switch"), ())

    # ------------------------------------------------------------------ change a number, apply, undo
    def snapshot(self, folder=None):
        folder = Path(folder or self.folder)
        return {f.name: f.read_bytes() for f in folder.iterdir() if f.is_file()}

    def test_parse_number_is_strict(self):
        for text, number in (("47", 47), (" 8 ", 8), ("0", None), ("", None), ("4 7", None), ("-3", None),
                             ("4x", None), ("\u00b2", None), ("9" * 5000, None)):
            self.assertEqual(viewmodel.parse_number(text), number, text)

    def test_a_preview_changes_nothing_and_says_so(self):
        before = self.snapshot()
        preview = viewmodel.preview_change(self.folder, "switch", 24, 900)
        self.assertTrue(preview.can_apply)
        self.assertFalse(preview.needs_confirmation)
        self.assertEqual(preview.lines[0], "Plan: switch 24 -> 900")
        self.assertIn("This is a preview. Nothing in your project was changed.", preview.lines)
        self.assertEqual(self.snapshot(), before)
        with self.assertRaises(ProjectError):
            viewmodel.preview_change(Path(self.tmp.name) / "nowhere", "switch", 1, 2)

    def test_reusing_the_earlier_read_gives_the_same_tree_preview_and_bytes(self):
        fresh = viewmodel.load(self.folder)
        again = viewmodel.load(self.folder, self.loaded)
        self.assertEqual([n.title for n in again.tree], [n.title for n in fresh.tree])
        self.assertEqual(again.problems, fresh.problems)
        self.assertEqual({k: v.signature for k, v in again.parts.items()}, {k: v.signature for k, v in fresh.parts.items()})
        plain = viewmodel.preview_change(self.folder, "switch", 24, 900)
        reused = viewmodel.preview_change(self.folder, "switch", 24, 900, again)
        self.assertEqual(reused.lines, plain.lines)
        self.assertEqual(reused.plan, plain.plan)

    def test_an_apply_that_reuses_the_read_still_notices_a_file_changed_behind_its_back(self):
        preview = viewmodel.preview_change(self.folder, "switch", 24, 900, self.loaded)
        path = self.folder / "Troops.json"
        path.write_bytes(path.read_bytes() + b" ")
        before = self.snapshot()
        outcome = viewmodel.apply_change(preview, True)
        self.assertFalse(outcome.ok)
        self.assertEqual(self.snapshot(), before)

    def test_an_apply_with_the_reused_read_writes_the_same_bytes_as_without(self):
        other = write_project(Path(self.tmp.name) / "copy" / "data", project_data())
        a = viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900, self.loaded), True)
        b = viewmodel.apply_change(viewmodel.preview_change(other, "switch", 24, 900), True)
        self.assertTrue(a.ok and b.ok)
        for f in sorted(self.folder.glob("*.json")):
            self.assertEqual(f.read_bytes(), (other / f.name).read_bytes(), f.name)

    def test_progress_words_name_the_file_and_count_when_they_can(self):
        self.assertEqual(viewmodel.describe_progress("Writing Map012.json", 3, 20), "Writing Map012.json (3 of 20)")
        self.assertEqual(viewmodel.describe_progress("Making the plan"), "Making the plan…")
        self.assertEqual(viewmodel.describe_progress("Reading", 0, 0), "Reading…")

    def test_a_failing_progress_callback_changes_no_result(self):
        def broken(*args):
            raise RuntimeError("the screen is gone")
        plain = viewmodel.preview_change(self.folder, "switch", 24, 900)
        self.assertEqual(viewmodel.preview_change(self.folder, "switch", 24, 900, progress=broken).plan, plain.plan)
        self.assertEqual([n.title for n in viewmodel.load(self.folder, progress=broken).tree],
                         [n.title for n in self.loaded.tree])

    # -- editing the text of a page --------------------------------------------------------------

    def files_bytes(self):
        return {p.name: p.read_bytes() for p in sorted(self.folder.glob("*.json"))}

    def edited_page(self, old="if variable 4 >= 10", new="if variable 4 >= 11"):
        page = viewmodel.page_text(self.loaded, self.page())
        self.assertIn(old, page.text)
        return page, page.text.replace(old, new)

    def test_the_text_of_a_page_is_what_print_writes_with_its_base_line(self):
        page = viewmodel.page_text(self.loaded, self.page())
        self.assertEqual(page.title, "Map001.json \u00b7 event 1 (Innkeeper) \u00b7 page 1")
        self.assertEqual(page.file, "Map001.json")
        self.assertIn("#! base sha256:", page.text)
        self.assertIn("  page 1\n", page.text)
        self.assertTrue(page.text.endswith("end file\n"))
        self.assertIsNone(viewmodel.page_text(self.loaded, self.loaded.tree[1]))          # a file: no page

    def test_the_text_to_edit_is_a_page_an_event_or_a_whole_file(self):
        node = self.loaded.tree[0] if self.loaded.tree[0].title == "Map001.json" else next(
            n for n in self.loaded.tree if n.title == "Map001.json")
        whole = viewmodel.text_to_edit(self.loaded, node)
        self.assertEqual((whole.scope, whole.file), ("file", "Map001.json"))
        self.assertIn("  page 1\n", whole.text)
        self.assertIn("  page 2\n", whole.text)
        event = viewmodel.text_to_edit(self.loaded, node.children[0])
        self.assertEqual(event.scope, "event")
        self.assertIn("event 1 (Innkeeper) \u00b7 2 pages", event.title)
        self.assertIn("  page 1\n", event.text)
        self.assertIn("  page 2\n", event.text)
        self.assertLess(len(event.text), len(whole.text))
        page = viewmodel.text_to_edit(self.loaded, node.children[0].children[0])
        self.assertEqual((page.scope, page.text), ("page", viewmodel.page_text(self.loaded, node.children[0].children[0]).text))
        command = node.children[0].children[0].children
        if command:
            self.assertIsNone(viewmodel.text_to_edit(self.loaded, command[0]))

    def test_several_files_are_one_preview_one_apply_one_backup_one_undo(self):
        names = [n for n, _ in viewmodel.files_with_text(self.loaded)]
        self.assertEqual(names, ["CommonEvents.json", "Map001.json", "Troops.json"])
        texts = {t.file: t.text for t in viewmodel.texts_of_files(self.loaded, ["Map001.json", "CommonEvents.json"])}
        self.assertEqual(list(texts), ["Map001.json", "CommonEvents.json"])
        texts["Map001.json"] = texts["Map001.json"].replace("if variable 4 >= 10", "if variable 4 >= 11")
        texts["CommonEvents.json"] = texts["CommonEvents.json"].replace("change gold += 100", "change gold += 250")
        before = self.files_bytes()
        preview = viewmodel.preview_texts_change(self.folder, texts)
        self.assertTrue(preview.can_apply, preview.lines)
        self.assertEqual(before, self.files_bytes())
        self.assertIn("2 files read", " ".join(preview.lines))
        self.assertTrue(viewmodel.apply_text_change(preview).ok)
        changed = {n for n in before if before[n] != self.files_bytes()[n]}
        self.assertEqual(changed, {"Map001.json", "CommonEvents.json"})
        rows = viewmodel.backup_rows(self.folder).rows
        self.assertEqual(len(rows), 1)                                   # one operation for both files
        self.assertEqual(rows[0].files, ("CommonEvents.json", "Map001.json"))
        self.assertTrue(viewmodel.undo_last(self.folder).ok)
        self.assertEqual(before, self.files_bytes())

    def test_a_mistake_in_one_of_several_texts_names_that_text_and_changes_nothing(self):
        texts = {t.file: t.text for t in viewmodel.texts_of_files(self.loaded, ["Map001.json", "CommonEvents.json"])}
        texts["CommonEvents.json"] = texts["CommonEvents.json"].replace("change gold += 100", "this is not a command ((")
        before = self.files_bytes()
        try:
            preview = viewmodel.preview_texts_change(self.folder, texts)
        except ProjectError as e:
            self.assertIn("your text of CommonEvents.json", str(e))
            self.assertNotIn(tempfile.gettempdir(), str(e))
        else:
            self.assertFalse(preview.can_apply)
            self.assertIn("your text of CommonEvents.json", " ".join(preview.lines))
        self.assertEqual(before, self.files_bytes())

    def test_the_text_of_a_file_is_only_printed_when_it_is_asked_for(self):
        from unittest import mock
        node = next(n for n in self.loaded.tree if n.title == "Map001.json")
        with mock.patch("rpg_story_window.viewmodel.texts.print_file", wraps=viewmodel.texts.print_file) as printed:
            whole = viewmodel.text_to_edit(self.loaded, node)
            event = viewmodel.text_to_edit(self.loaded, node.children[0])
            self.assertEqual((whole.title, event.scope, whole.scope), ("Map001.json \u00b7 all of the file", "event", "file"))
            self.assertEqual(printed.call_count, 0)                       # selecting a row prints nothing
            self.assertIn("end file", whole.text)
            self.assertIn("end file", whole.text)
            self.assertEqual(printed.call_count, 1)                       # printed once, however often it is read

    def test_an_edit_in_the_text_of_a_whole_file_or_event_is_applied_and_undone(self):
        for pick in ("file", "event"):
            with self.subTest(scope=pick):
                node = next(n for n in self.loaded.tree if n.title == "Map001.json")
                node = node if pick == "file" else node.children[0]
                text = viewmodel.text_to_edit(self.loaded, node)
                self.assertIn("if variable 4 >= 10", text.text)
                before = self.files_bytes()
                preview = viewmodel.preview_text_change(self.folder, text.file, text.text.replace("if variable 4 >= 10", "if variable 4 >= 11"))
                self.assertTrue(preview.can_apply, preview.lines)
                self.assertEqual(before, self.files_bytes())
                self.assertTrue(viewmodel.apply_text_change(preview).ok)
                self.assertNotEqual(before, self.files_bytes())
                self.assertTrue(viewmodel.undo_last(self.folder).ok)
                self.assertEqual(before, self.files_bytes())

    def test_unchanged_text_has_nothing_to_apply(self):
        page = viewmodel.page_text(self.loaded, self.page())
        preview = viewmodel.preview_text_change(self.folder, page.file, page.text)
        self.assertFalse(preview.can_apply)
        self.assertIn("so there is nothing to change", " ".join(preview.lines))

    def test_an_edit_previews_as_a_diff_and_changes_nothing(self):
        page, edited = self.edited_page()
        before = self.files_bytes()
        steps = []
        preview = viewmodel.preview_text_change(self.folder, page.file, edited,
                                                lambda text, done=None, total=None: steps.append(text))
        self.assertTrue(preview.can_apply)
        self.assertFalse(preview.needs_confirmation)
        text = "\n".join(preview.lines)
        self.assertIn("1 command list would change", text)
        self.assertIn("if variable 4 >= 11", text)
        self.assertEqual(steps, ["Checking your text against the project"])
        self.assertEqual(self.files_bytes(), before)
        self.assertTrue(viewmodel.apply_enabled(preview, False))

    def test_a_mistake_in_the_text_is_refused_in_plain_words_without_a_temporary_path(self):
        import tempfile as tempfile_module
        page, edited = self.edited_page(old="  end page", new="  end pagee")
        preview = viewmodel.preview_text_change(self.folder, page.file, edited)
        self.assertFalse(preview.can_apply)
        text = "\n".join(preview.lines)
        self.assertIn("your text", text)
        self.assertNotIn(tempfile_module.gettempdir(), text)
        self.assertNotIn(".rpgsa", text.replace("your text", ""))

    def test_text_that_is_no_text_at_all_is_a_message_not_a_crash(self):
        preview = viewmodel.preview_text_change(self.folder, "Map001.json", "hello\n")
        self.assertFalse(preview.can_apply)
        self.assertNotIn("Traceback", "\n".join(preview.lines))

    def test_text_printed_before_the_project_changed_is_refused(self):
        page, edited = self.edited_page()
        path = self.folder / "Map001.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["events"][1]["pages"][0]["list"][0]["parameters"][1] = 12            # the editor saved meanwhile
        path.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
        preview = viewmodel.preview_text_change(self.folder, page.file, edited)
        self.assertFalse(preview.can_apply)
        self.assertIn("changed since", "\n".join(preview.lines))

    def test_a_temporary_folder_inside_the_project_is_refused_and_nothing_is_written_there(self):
        page, edited = self.edited_page()
        inside = self.folder / "tmp"
        inside.mkdir()
        before = self.files_bytes()
        old = tempfile.tempdir
        tempfile.tempdir = str(inside)
        try:
            with self.assertRaises(ProjectError) as raised:
                viewmodel.preview_text_change(self.folder, page.file, edited)
        finally:
            tempfile.tempdir = old
        self.assertIn("temporary folder is inside the game folder", str(raised.exception))
        self.assertEqual(list(inside.iterdir()), [])
        self.assertEqual(self.files_bytes(), before)

    def test_a_temporary_folder_inside_the_game_folder_beside_the_data_folder_is_refused_too(self):
        page, edited = self.edited_page()
        game = self.folder.parent                                  # the folder that holds `data`
        old = tempfile.tempdir
        tempfile.tempdir = str(game)
        try:
            with self.assertRaises(ProjectError):
                viewmodel.preview_text_change(game, page.file, edited)
        finally:
            tempfile.tempdir = old

    def test_a_data_only_project_directly_under_the_temporary_folder_can_be_previewed(self):
        scratch = Path(self.tmp.name) / "scratch"
        scratch.mkdir()
        folder = write_project(scratch / "GameData", project_data())
        loaded = viewmodel.load(folder)
        node = next(n for n in loaded.tree if n.title == "Map001.json")
        page = viewmodel.page_text(loaded, next(p for p in node.children[0].children if p.title == "page 1"))
        old = tempfile.tempdir
        tempfile.tempdir = str(scratch)
        try:
            preview = viewmodel.preview_text_change(folder, page.file, page.text.replace("if variable 4 >= 10",
                                                                                      "if variable 4 >= 11"))
        finally:
            tempfile.tempdir = old
        self.assertTrue(preview.can_apply)

    def test_a_temporary_folder_that_fails_is_a_message_so_the_editor_can_come_back(self):
        from unittest import mock
        page, edited = self.edited_page()
        with mock.patch.object(Path, "write_text", side_effect=OSError(28, "No space left on device")):
            with self.assertRaises(ProjectError) as raised:
                viewmodel.preview_text_change(self.folder, page.file, edited)
        self.assertIn("No space left on device", str(raised.exception))
        self.assertIn("still in the editor", str(raised.exception))

    def test_an_edit_is_applied_checked_and_undone(self):
        page, edited = self.edited_page()
        before = self.files_bytes()
        preview = viewmodel.preview_text_change(self.folder, page.file, edited)
        steps = []
        outcome = viewmodel.apply_text_change(preview, lambda text, done=None, total=None: steps.append((text, done, total)))
        self.assertTrue(outcome.ok, outcome.lines)
        self.assertIn("Done: 1 command list changed in 1 file (Map001.json).", outcome.lines[0])
        self.assertIn(("Writing Map001.json", 1, 1), steps)
        after = self.files_bytes()
        self.assertEqual({k for k in after if after[k] != before[k]}, {"Map001.json"})
        self.assertIn(b'"parameters":[1,4,0,11,1]', after["Map001.json"])
        found = viewmodel.last_change(self.folder)
        self.assertEqual(found.label, "your text edit in Map001.json")
        self.assertTrue(viewmodel.undo_last(self.folder, found.operation).ok)
        self.assertEqual(self.files_bytes(), before)

    def test_an_apply_after_the_file_changed_behind_the_preview_writes_nothing(self):
        page, edited = self.edited_page()
        preview = viewmodel.preview_text_change(self.folder, page.file, edited)
        path = self.folder / "Map001.json"
        path.write_bytes(path.read_bytes() + b" ")
        before = self.files_bytes()
        outcome = viewmodel.apply_text_change(preview)
        self.assertFalse(outcome.ok)
        self.assertEqual(self.files_bytes(), before)

    def test_a_refused_preview_cannot_be_applied_even_when_asked(self):
        preview = viewmodel.preview_text_change(self.folder, "Map001.json", "hello\n")
        before = self.files_bytes()
        self.assertFalse(viewmodel.apply_text_change(preview).ok)
        self.assertEqual(self.files_bytes(), before)

    def test_a_progress_callback_that_fails_changes_nothing_in_a_text_apply(self):
        page, edited = self.edited_page()
        def broken(*args):
            raise RuntimeError("the screen is gone")
        preview = viewmodel.preview_text_change(self.folder, page.file, edited, broken)
        self.assertTrue(viewmodel.apply_text_change(preview, broken).ok)

    def test_progress_changes_no_result(self):
        steps = []
        said = lambda text, done=None, total=None: steps.append((text, done, total))   # noqa: E731
        plain = viewmodel.preview_change(self.folder, "switch", 24, 900)
        told = viewmodel.preview_change(self.folder, "switch", 24, 900, progress=said)
        self.assertEqual((told.lines, told.plan), (plain.lines, plain.plan))
        self.assertEqual([s for s in steps if s[0].startswith("Reading")][-1], ("Reading Troops.json", 3, 3))
        self.assertEqual(steps[-1][0], "Making the plan")
        loaded = viewmodel.load(self.folder, progress=said)
        self.assertEqual([n.title for n in loaded.tree], [n.title for n in self.loaded.tree])
        self.assertEqual(steps[-1][0], "Building the tree")
        steps.clear()
        outcome = viewmodel.apply_change(told, True, said)
        self.assertTrue(outcome.ok)
        self.assertIn(("Writing Map001.json", 1, 1), steps)
        steps.clear()
        self.assertTrue(viewmodel.undo_last(self.folder, progress=said).ok)
        self.assertIn(("Putting back Map001.json", 1, 1), steps)

    def test_a_preview_that_cannot_list_or_parse_the_project_is_a_message(self):
        from unittest import mock
        with mock.patch("rpg_story_adjuster.project.event_file_names", side_effect=PermissionError(13, "denied")):
            with self.assertRaises(ProjectError) as caught:
                viewmodel.preview_change(self.folder, "switch", 24, 900)
        self.assertIn("could not be read", str(caught.exception))
        path = self.folder / "Map001.json"
        path.write_text("[" * 100000 + "]" * 100000, encoding="utf-8")        # nested far too deeply
        preview = viewmodel.preview_change(self.folder, "switch", 24, 900)
        self.assertTrue(any("nested far too deeply" in str(p) for p in preview.plan.coverage.problems))
        self.assertTrue(preview.needs_confirmation)                           # an incomplete search

    def test_a_number_that_is_taken_cannot_be_applied(self):
        preview = viewmodel.preview_change(self.folder, "switch", 24, 28)       # 28 is a page condition
        self.assertFalse(preview.can_apply)
        self.assertFalse(viewmodel.apply_enabled(preview, True))
        self.assertTrue(any("cannot be applied" in line for line in preview.lines))
        outcome = viewmodel.apply_change(preview, True)
        self.assertFalse(outcome.ok)
        self.assertIn("cannot be applied", " ".join(outcome.lines))

    def test_apply_then_undo_puts_back_every_byte(self):
        before = self.snapshot()
        preview = viewmodel.preview_change(self.folder, "switch", 24, 900)
        self.assertEqual(viewmodel.last_change(self.folder), viewmodel.Undoable())
        outcome = viewmodel.apply_change(preview, False)
        self.assertTrue(outcome.ok, outcome.lines)
        self.assertTrue(outcome.lines[0].startswith("Done: 4 numbers changed in"), outcome.lines)
        self.assertTrue(any(line.startswith("Backup of the originals: ") for line in outcome.lines))
        self.assertNotEqual(self.snapshot(), before)
        loaded = viewmodel.load(self.folder)
        self.assertEqual(viewmodel.find_uses(loaded, "switch", 24).uses, ())
        self.assertEqual(len(viewmodel.find_uses(loaded, "switch", 900).uses), 2)     # 4 numbers, in 2 places (the editor keeps copies)
        self.assertEqual(viewmodel.last_change(self.folder).label, "switch 24 -> 900")
        undone = viewmodel.undo_last(self.folder)
        self.assertTrue(undone.ok, undone.lines)
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(viewmodel.last_change(self.folder), viewmodel.Undoable())
        again = viewmodel.undo_last(self.folder)                       # nothing left: a sentence, not an error
        self.assertFalse(again.ok)
        self.assertIn("nothing to undo", " ".join(again.lines).lower())

    def test_trouble_with_the_backups_is_a_sentence_for_apply_undo_and_the_label(self):
        from unittest import mock
        self.assertTrue(viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False).ok)
        preview = viewmodel.preview_change(self.folder, "switch", 900, 901)     # a second change, then trouble
        before = self.snapshot()
        broken = mock.patch("rpg_story_adjuster.apply._manifests", side_effect=PermissionError("denied"))
        with broken:
            outcome = viewmodel.apply_change(preview, False)
            undone = viewmodel.undo_last(self.folder)
            found = viewmodel.last_change(self.folder)
        for lines in (outcome.lines, undone.lines, (found.problem,)):
            self.assertIn("backups of this project could not be used", " ".join(lines))
        self.assertFalse(outcome.ok or undone.ok)
        self.assertEqual((found.label, self.snapshot()), ("", before))

    def test_a_backup_from_a_newer_tool_is_reported_not_called_empty(self):
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False)
        manifest = next((self.folder / "_rpgsa_backups").rglob("manifest.json"), None) or \
            next(self.folder.rglob("manifest.json"))
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["min_reader_version"] = 999
        manifest.write_text(json.dumps(data), encoding="utf-8")
        found = viewmodel.last_change(self.folder)
        self.assertEqual(found.label, "")
        self.assertIn("newer version of this tool", found.problem)

    def test_the_label_follows_undos_own_choice_including_a_failed_rollback(self):
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False)
        manifest = next(self.folder.rglob("manifest.json"))
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["status"] = "rollback-failed"
        manifest.write_text(json.dumps(data), encoding="utf-8")
        found = viewmodel.last_change(self.folder)
        self.assertTrue(found.label.startswith("switch 24 -> 900 (it could not be fully put back"), found)

    def test_undo_restores_the_operation_that_was_asked_about_not_a_newer_one(self):
        first = viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False)
        self.assertTrue(first.ok)
        asked = viewmodel.last_change(self.folder)
        self.assertTrue(asked.operation)
        self.assertTrue(viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 900, 901), False).ok)
        newer = viewmodel.last_change(self.folder)
        self.assertNotEqual(asked.operation, newer.operation)
        after = self.snapshot()
        refused = viewmodel.undo_last(self.folder, asked.operation)     # the older one: its files changed again since
        self.assertFalse(refused.ok)
        self.assertEqual(self.snapshot(), after)
        self.assertTrue(viewmodel.undo_last(self.folder, newer.operation).ok)

    def test_the_backup_list_names_each_change_newest_first_and_says_which_can_be_put_back(self):
        self.assertEqual(viewmodel.backup_rows(self.folder), viewmodel.BackupList())
        self.assertTrue(viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False).ok)
        self.assertTrue(viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 900, 901), False).ok)
        listing = viewmodel.backup_rows(self.folder)
        self.assertEqual([r.what for r in listing.rows], ["switch 900 -> 901", "switch 24 -> 900"])
        self.assertEqual([r.state for r in listing.rows], ["Applied", "Applied"])
        newer, older = listing.rows
        self.assertRegex(newer.when, r"^\d{4}-\d\d-\d\d \d\d:\d\d$")
        self.assertTrue(newer.can_put_back)
        self.assertFalse(older.can_put_back)                       # its files were changed again since
        self.assertIn("Put back the later changes first", older.detail)
        self.assertIn("Map001.json", newer.detail)
        before = self.snapshot()
        self.assertTrue(viewmodel.undo_last(self.folder, newer.operation).ok)
        listing = viewmodel.backup_rows(self.folder)
        self.assertEqual([(r.state, r.can_put_back) for r in listing.rows], [("Put back", False), ("Applied", True)])
        self.assertIn("already put back", listing.rows[0].detail)
        self.assertNotEqual(self.snapshot(), before)
        self.assertTrue(viewmodel.undo_last(self.folder, listing.rows[1].operation).ok)   # now the older one can go

    def test_listing_the_backups_changes_nothing_and_a_broken_backup_is_a_sentence(self):
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False)
        before = self.snapshot()
        viewmodel.backup_rows(self.folder)
        self.assertEqual(self.snapshot(), before)
        manifest = next(self.folder.rglob("manifest.json"))
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data["min_reader_version"] = 999
        manifest.write_text(json.dumps(data), encoding="utf-8")
        listing = viewmodel.backup_rows(self.folder)
        self.assertEqual(listing.rows, ())
        self.assertIn("newer version of this tool", listing.problem)

    def test_a_failed_rollback_is_listed_with_its_reason(self):
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False)
        manifest = next(self.folder.rglob("manifest.json"))
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data.update(status="rollback-failed", reason="disk full", failed_files=["Map001.json"])
        manifest.write_text(json.dumps(data), encoding="utf-8")
        (row,) = viewmodel.backup_rows(self.folder).rows
        self.assertEqual(row.state, "Failed, some files not put back")
        self.assertIn("What went wrong: disk full", row.detail)
        self.assertTrue(row.can_put_back)

    def test_a_missing_or_damaged_backup_copy_is_said_before_the_click(self):
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False)
        copy = next(p for p in self.folder.rglob("Map001.json") if ".story-adjuster" in str(p))
        original = copy.read_bytes()
        copy.write_bytes(original + b" ")
        (row,) = viewmodel.backup_rows(self.folder).rows
        self.assertFalse(row.can_put_back)
        self.assertIn("backup copy of Map001.json is damaged", row.detail)
        copy.unlink()
        (row,) = viewmodel.backup_rows(self.folder).rows
        self.assertFalse(row.can_put_back)
        self.assertIn("backup copy of Map001.json is missing", row.detail)
        copy.write_bytes(original)
        self.assertTrue(viewmodel.backup_rows(self.folder).rows[0].can_put_back)
        self.assertTrue(viewmodel.undo_last(self.folder, row.operation).ok)

    def test_after_a_failed_rollback_a_file_edited_since_is_not_offered(self):
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False)
        manifest = next(self.folder.rglob("manifest.json"))
        data = json.loads(manifest.read_text(encoding="utf-8"))
        data.update(status="rollback-failed", reason="x", failed_files=["Map001.json"], residual={"Map001.json": None})
        manifest.write_text(json.dumps(data), encoding="utf-8")
        target = self.folder / "Map001.json"
        target.write_bytes(target.read_bytes() + b"\n")              # the person saved it since: not after, not residual
        (row,) = viewmodel.backup_rows(self.folder).rows
        self.assertFalse(row.can_put_back)
        self.assertIn("changed after this change", row.detail)

    def test_the_list_reads_each_file_once_however_long_the_history(self):
        from unittest import mock
        from rpg_story_adjuster import apply
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 24, 900), False)
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 900, 901), False)
        viewmodel.apply_change(viewmodel.preview_change(self.folder, "switch", 901, 902), False)
        real = apply._sha
        with mock.patch("rpg_story_adjuster.apply._sha", side_effect=real) as sha:
            viewmodel.backup_rows(self.folder)
        current = [c for c in sha.call_args_list]                     # the files now, once each; the backup copies once per row
        self.assertLessEqual(len(current), 1 + 3, current)

    def test_a_rows_address_survives_a_change_of_its_end_and_of_its_words(self):
        from rpg_story_adjuster.explore import Node
        page = Node("page", "Map001.json", file="Map001.json", number=1, records=(0, 8))
        longer = Node("page", "Map001.json", file="Map001.json", number=1, records=(0, 9))
        self.assertEqual(viewmodel.place_key(page), viewmodel.place_key(longer))      # a command was added to the page
        command = Node("command", "set switch 5 = ON", file="Map001.json", records=(3, 4))
        edited = Node("command", "set switch 5 = OFF", file="Map001.json", records=(3, 4))
        self.assertEqual(viewmodel.place_key(command), viewmodel.place_key(edited))
        self.assertNotEqual(viewmodel.place_key(command), viewmodel.place_key(Node("command", "x", file="Map001.json", records=(4, 5))))
        self.assertEqual(viewmodel.place_key(Node("when", "when 0", file="Map001.json"))[3], None)

    def test_the_gaps_line_is_for_an_incomplete_search_and_the_left_line_for_known_leftovers(self):
        (self.folder / "Map002.json").write_text("{ not json", encoding="utf-8")
        preview = viewmodel.preview_change(self.folder, "switch", 24, 900)
        self.assertTrue(preview.needs_confirmation)
        lines = viewmodel.apply_change(preview, True).lines
        self.assertTrue(any("search had gaps" in line for line in lines), lines)
        self.assertFalse(any("some uses stay on the old number" in line for line in lines), lines)

    def test_a_file_changed_after_the_preview_stops_the_apply(self):
        preview = viewmodel.preview_change(self.folder, "switch", 24, 900)
        path = self.folder / "Map001.json"
        path.write_bytes(path.read_bytes() + b" ")                      # the editor saved in between
        before = self.snapshot()
        outcome = viewmodel.apply_change(preview, True)
        self.assertFalse(outcome.ok)
        self.assertEqual(self.snapshot(), before)

    def test_a_plan_that_leaves_uses_behind_needs_the_confirmation(self):
        data = project_data()
        data["Map001.json"]["events"][1]["pages"][1]["list"] = [
            command(355, ["$gameSwitches.value(24)"]), command(0, [])]
        folder = write_project(Path(self.tmp.name) / "script", data)
        preview = viewmodel.preview_change(folder, "switch", 24, 900)
        self.assertTrue(preview.can_apply)
        self.assertTrue(preview.needs_confirmation)
        self.assertFalse(viewmodel.apply_enabled(preview, False))
        self.assertTrue(viewmodel.apply_enabled(preview, True))
        before = self.snapshot(folder)
        refused = viewmodel.apply_change(preview, False)
        self.assertFalse(refused.ok)
        self.assertEqual(self.snapshot(folder), before)
        self.assertTrue(viewmodel.apply_change(preview, True).ok)

    def test_a_use_in_a_file_the_tree_does_not_show_is_not_located(self):
        self.assertIsNone(viewmodel.locate(self.loaded, "Nowhere.json", ("events", 1, "pages", 0, "list", 0)))
        self.assertIsNone(viewmodel.locate(self.loaded, "Map001.json", ("events", 99, "pages", 0, "list", 0)))

    def test_raw_rows_are_marked(self):
        raw = explore.Node(explore.COMMAND, "raw 999 []", raw=True)
        self.assertEqual(viewmodel.title_of(raw), "raw 999 []  [raw]")
        self.assertEqual(viewmodel.title_of(explore.Node(explore.COMMAND, "wait 3")), "wait 3")

    def test_load_reads_the_map_names_and_the_picker_says_them(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data")
            self.assertEqual(viewmodel.load(folder).maps, {})                         # no MapInfos.json: nothing changes
            self.assertEqual(viewmodel.files_with_text(viewmodel.load(folder))[1][0], "Map001.json")
            (folder / "MapInfos.json").write_text(json.dumps(
                [None, {"id": 1, "name": "Hall", "parentId": 0}]), encoding="utf-8")
            loaded = viewmodel.load(folder)
            self.assertEqual(loaded.maps["Map001.json"].path, ("Hall",))
            picks = dict(viewmodel.files_with_text(loaded))
            self.assertTrue(picks["Map001.json"].startswith("Hall — "), picks["Map001.json"])
            self.assertFalse(picks["CommonEvents.json"].startswith("Hall"))

    def test_map_properties_name_the_parent_and_the_maps_inside(self):
        from rpg_story_adjuster.project import MapName
        maps = {"Map019.json": MapName("Campus", ("Campus",), 0, 1),
                "Map028.json": MapName("Campus_Night", ("Campus", "Campus_Night"), 19, 149),
                "Map030.json": MapName("Room", ("Campus", "Campus_Night", "Room"), 28, 150),
                "Map031.json": MapName("", ("Map031",), 99, 3)}
        props = lambda name: dict(viewmodel.map_properties(maps, name))             # noqa: E731
        self.assertEqual(props("Map028.json"), {"map name": "Campus_Night", "map path": "Campus › Campus_Night",
                                                "parent map": "Map019.json (Campus)",
                                                "maps inside it": "1: Map030.json (Room)"})
        self.assertEqual(props("Map019.json")["parent map"], "none (a top-level map)")
        self.assertNotIn("maps inside it", props("Map030.json"))
        self.assertEqual(props("Map031.json")["map name"], "(none)")
        self.assertEqual(props("Map031.json")["parent map"], "Map099.json (not listed in MapInfos.json)")
        many = dict(maps)
        for n in range(40, 47):
            many[f"Map{n:03}.json"] = MapName(f"Kid{n}", ("Campus", f"Kid{n}"), 19, n)
        self.assertEqual(dict(viewmodel.map_properties(many, "Map019.json"))["maps inside it"],
                         "8: Map040.json (Kid40), Map041.json (Kid41), Map042.json (Kid42), "
                         "Map043.json (Kid43) and 4 more")            # in the editor's order, then the rest

    def test_details_of_a_map_file_carry_the_map_lines_only_when_known(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data")
            node = next(n for n in viewmodel.load(folder).tree if n.file == "Map001.json")
            self.assertNotIn("parent map", dict(viewmodel.details(viewmodel.load(folder), node).properties))
            (folder / "MapInfos.json").write_text(json.dumps([None, {"id": 1, "name": "Hall", "parentId": 0}]),
                                                  encoding="utf-8")
            loaded = viewmodel.load(folder)
            node = next(n for n in loaded.tree if n.file == "Map001.json")
            self.assertEqual(dict(viewmodel.details(loaded, node).properties)["map name"], "Hall")
            common = next(n for n in loaded.tree if n.file == "CommonEvents.json")
            self.assertNotIn("map name", dict(viewmodel.details(loaded, common).properties))

    def test_self_parent_and_empty_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data")
            (folder / "Map005.json").write_text(json.dumps({"events": [None], "data": [0]}), encoding="utf-8")
            (folder / "Map008.json").write_text(json.dumps(
                {"events": [None, {"id": 1, "name": "E", "pages": []}], "data": [0]}), encoding="utf-8")
            (folder / "MapInfos.json").write_text(json.dumps([
                None, {"id": 5, "name": "Loop", "parentId": 5}, {"id": 8, "name": "Bare", "parentId": 0}]), encoding="utf-8")
            loaded = viewmodel.load(folder)
            rows = {node.title: node for node in loaded.tree}
            self.assertEqual(rows["Map005.json"].summary, "no events")
            note = dict(viewmodel.details(loaded, rows["Map005.json"]).properties)
            self.assertEqual(note["note"], "This map has no events.")
            self.assertNotIn("maps inside it", note)
            bare = dict(viewmodel.details(loaded, rows["Map008.json"]).properties)["note"]
            self.assertNotIn("problems", bare)
            self.assertIn("none of them has an event page", bare)

    def test_maps_without_events_get_a_row_of_their_own(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data")
            (folder / "Map003.json").write_text(json.dumps({"events": [None], "data": [0]}), encoding="utf-8")   # no events
            (folder / "Map004.json").write_text("{not json", encoding="utf-8")                                   # unreadable
            (folder / "Map007.json").write_text(json.dumps(                                                      # events, bad list
                {"events": [None, {"id": 1, "name": "E", "pages": [{"list": "bad"}]}], "data": [0]}), encoding="utf-8")
            (folder / "MapInfos.json").write_text(json.dumps([
                None, {"id": 1, "name": "Hall", "parentId": 3}, {"id": 3, "name": "\\goodies", "parentId": 0},
                {"id": 4, "name": "Broken", "parentId": 0}, {"id": 5, "name": "Ghost", "parentId": 3},
                {"id": 6, "name": "", "parentId": 0}, {"id": 7, "name": "Odd", "parentId": 0}]), encoding="utf-8")
            loaded = viewmodel.load(folder)
            rows = {node.title: node for node in loaded.tree}
            self.assertEqual([n.title for n in loaded.tree],
                             sorted(n.title for n in loaded.tree), "the rows are in file-name order")
            folder_row = rows["Map003.json"]
            self.assertEqual((folder_row.kind, folder_row.summary), (viewmodel.MAP_ONLY, "no events, a folder for 2 maps"))
            self.assertEqual(rows["Map005.json"].summary, "not in the data folder")            # listed, but no file
            self.assertEqual(rows["Map006.json"].summary, "not in the data folder")
            self.assertNotIn("Map004.json", rows, "an unreadable file is told as a problem, not as an empty map")
            self.assertEqual(rows["Map007.json"].summary, "events, but no commands to show")      # not "no events"
            self.assertIn("has events", dict(viewmodel.details(loaded, rows["Map007.json"]).properties)["note"])
            self.assertTrue(any("Map007.json" in p for p in loaded.problems), "the read problem is still told")
            self.assertEqual(rows["Map001.json"].kind, explore.FILE)                            # a map with events: as before
            self.assertEqual(viewmodel.title_of(folder_row, loaded.maps), "Map003.json  —  \\goodies")
            self.assertEqual(viewmodel.title_of(rows["Map006.json"], loaded.maps), "Map006.json")
            props = dict(viewmodel.details(loaded, folder_row).properties)
            self.assertEqual(props["map name"], "\\goodies")
            self.assertIn("only serves as a folder for other maps", props["note"])
            self.assertIn("not in the data folder", dict(viewmodel.details(loaded, rows["Map005.json"]).properties)["note"])
            self.assertIsNone(viewmodel.text_to_edit(loaded, folder_row), "a map without events has no text to edit")
            self.assertEqual([f for f, _ in viewmodel.files_with_text(loaded)],
                             [n.title for n in loaded.tree if n.kind == explore.FILE], "the picker lists real files only")
            self.assertFalse(loaded.empty)

    def test_events_of_tells_none_some_and_unknown(self):
        self.assertEqual(viewmodel.events_of({"events": [None], "data": [0]}), viewmodel.NO_EVENTS)
        self.assertEqual(viewmodel.events_of({"events": []}), viewmodel.NO_EVENTS)
        self.assertEqual(viewmodel.events_of({"events": [None, {"id": 1}]}), viewmodel.SOME_EVENTS)
        self.assertEqual(viewmodel.events_of({"events": {"1": {}}}), viewmodel.SOME_EVENTS)   # not a map's list
        self.assertEqual(viewmodel.events_of({"data": [0]}), viewmodel.EVENTS_UNKNOWN)         # no list at all
        self.assertEqual(viewmodel.events_of({"events": None}), viewmodel.EVENTS_UNKNOWN)
        self.assertEqual(viewmodel.events_of([1, 2]), viewmodel.EVENTS_UNKNOWN)

    def test_map_without_a_list_of_events_is_not_called_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data")
            (folder / "Map009.json").write_text(json.dumps({"data": [0]}), encoding="utf-8")
            (folder / "MapInfos.json").write_text(json.dumps([None, {"id": 9, "name": "Odd", "parentId": 0}]),
                                                  encoding="utf-8")
            loaded = viewmodel.load(folder)
            row = {n.title: n for n in loaded.tree}["Map009.json"]
            self.assertEqual(row.summary, "no list of events in the file")
            note = dict(viewmodel.details(loaded, row).properties)["note"]
            self.assertIn("cannot tell", note)
            self.assertNotIn("no events", note.lower())

    def test_the_folder_counts_are_made_once_for_many_maps(self):
        maps = {f"Map{n:03}.json": MapName(f"M{n}", (f"M{n}",), 1 if n > 1 else 0, n) for n in range(1, 3001)}
        parts = {name: object() for name in maps}
        files = {name: {"events": [None]} for name in maps}
        import time
        start = time.perf_counter()
        tree = viewmodel.with_map_rows((), maps, files, parts)
        self.assertEqual(len(tree), 3000)
        self.assertEqual(tree[0].summary, "no events, a folder for 2999 maps")
        self.assertLess(time.perf_counter() - start, 2.0, "building the rows got slow (a scan for every row?)")

    def test_a_project_with_only_listed_maps_and_no_events_is_still_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data", {"Map001.json": {"events": [None], "data": [0]}})
            (folder / "MapInfos.json").write_text(json.dumps([None, {"id": 1, "name": "Hall"}]), encoding="utf-8")
            loaded = viewmodel.load(folder)
            self.assertEqual([n.kind for n in loaded.tree], [viewmodel.MAP_ONLY])
            self.assertTrue(loaded.empty)

    def test_a_map_row_says_the_name_and_the_place_from_mapinfos(self):
        from rpg_story_adjuster.project import MapName
        maps = {"Map028.json": MapName("Campus_Night", ("Campus", "Campus_Night"), 19, 149),
                "Map030.json": MapName("", ("Map030",)),
                "Map032.json": MapName("", ("Campus", "Campus_Night", "Map032"), 28)}
        file_row = explore.Node(explore.FILE, "Map028.json", file="Map028.json")
        self.assertEqual(viewmodel.title_of(file_row, maps), "Map028.json  —  Campus › Campus_Night")
        self.assertEqual(viewmodel.title_of(explore.Node(explore.FILE, "Map032.json", file="Map032.json"), maps),
                         "Map032.json  —  Campus › Campus_Night › Map032")                  # unnamed, but under other maps
        self.assertEqual(viewmodel.title_of(file_row), "Map028.json")                        # no MapInfos: as before
        self.assertEqual(viewmodel.title_of(explore.Node(explore.FILE, "Map030.json", file="Map030.json"), maps),
                         "Map030.json")                                                      # a map with no name says nothing
        self.assertEqual(viewmodel.title_of(explore.Node(explore.FILE, "Map031.json", file="Map031.json"), maps),
                         "Map031.json")                                                      # MapInfos does not know it
        event = explore.Node(explore.OWNER, "event 1", file="Map028.json")
        self.assertEqual(viewmodel.title_of(event, maps), "event 1")                         # only file rows


if __name__ == "__main__":
    unittest.main()
