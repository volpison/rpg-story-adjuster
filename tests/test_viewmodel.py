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

    def test_raw_rows_are_marked(self):
        raw = explore.Node(explore.COMMAND, "raw 999 []", raw=True)
        self.assertEqual(viewmodel.title_of(raw), "raw 999 []  [raw]")
        self.assertEqual(viewmodel.title_of(explore.Node(explore.COMMAND, "wait 3")), "wait 3")


if __name__ == "__main__":
    unittest.main()
