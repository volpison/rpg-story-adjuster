import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import explore  # noqa: E402
from rpg_story_adjuster.project import ProjectError  # noqa: E402
from rpg_story_window import viewmodel  # noqa: E402
from tests.fixtures import command, project_data, write_project  # noqa: E402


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

    def test_a_use_in_a_file_the_tree_does_not_show_is_not_located(self):
        self.assertIsNone(viewmodel.locate(self.loaded, "Nowhere.json", ("events", 1, "pages", 0, "list", 0)))
        self.assertIsNone(viewmodel.locate(self.loaded, "Map001.json", ("events", 99, "pages", 0, "list", 0)))

    def test_raw_rows_are_marked(self):
        raw = explore.Node(explore.COMMAND, "raw 999 []", raw=True)
        self.assertEqual(viewmodel.title_of(raw), "raw 999 []  [raw]")
        self.assertEqual(viewmodel.title_of(explore.Node(explore.COMMAND, "wait 3")), "wait 3")


if __name__ == "__main__":
    unittest.main()
