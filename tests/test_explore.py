import io
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from rpg_story_adjuster import blocks, cli, explore, printer  # noqa: E402
from rpg_story_adjuster.model import COMMANDS  # noqa: E402
from rpg_story_adjuster.walker import walk_files  # noqa: E402
import corpus  # noqa: E402
from tests.fixtures import command, project_data, write_project  # noqa: E402

CLOSERS = {412, 413, 404, 604, 605}


def corpus_files() -> dict:
    return corpus.project_data()


def all_nodes(nodes):
    for node in nodes:
        yield node
        yield from all_nodes(node.children)


class TreeTests(unittest.TestCase):
    def setUp(self):
        self.files = project_data()
        self.walk = walk_files(self.files)
        self.tree = explore.build_tree(self.files, self.walk)

    def test_files_events_and_pages(self):
        self.assertEqual([n.title for n in self.tree], ["CommonEvents.json", "Map001.json", "Troops.json"])
        map_node = self.tree[1]
        self.assertEqual([(o.title, o.number) for o in map_node.children], [("event 1 (Innkeeper)", 1), ("event 3", 3)])
        self.assertEqual([(p.title, p.number, p.expandable) for p in map_node.children[0].children],
                         [("page 1", 1, True), ("page 2", 2, True)])
        self.assertEqual(self.tree[0].children[0].expandable, True)          # a common event holds its list itself
        self.assertEqual(map_node.summary, "2 events, 12 records")

    def test_select(self):
        self.assertEqual([n.title for n in explore.select(self.tree, "Map001.json", 1, 2)], ["page 2"])
        self.assertEqual([n.title for n in explore.select(self.tree, "Map001.json")], ["Map001.json"])
        for args in (("Nope.json",), ("Map001.json", 9), ("Map001.json", 1, 9)):
            with self.assertRaises(ValueError):
                explore.select(self.tree, *args)

    def test_a_page_has_its_commands_only_when_asked(self):
        page = self.tree[1].children[0].children[0]
        self.assertEqual(page.children, ())
        cl = next(cl for cl in self.walk.lists if cl.path == page.list_path and cl.file == page.file)
        nodes = explore.list_nodes(self.files, cl)
        self.assertEqual([n.kind for n in nodes], [explore.BLOCK])
        self.assertEqual(nodes[0].title, "if variable 4 >= 10")


class SourceMapTests(unittest.TestCase):
    """The ranges must agree with the records and with the text, for every list of a corpus that has every shape."""

    def setUp(self):
        self.files = corpus_files()
        self.walk = walk_files(self.files)

    def lists(self):
        for cl in self.walk.lists:
            if cl.kind == COMMANDS:
                yield cl, explore.list_nodes(self.files, cl), printer.print_list(self.files[cl.file], cl)

    def test_the_top_level_ranges_cover_the_list_and_its_text(self):
        count = 0
        for cl, nodes, text in self.lists():
            count += 1
            if not nodes:                                    # only the list's own empty record
                self.assertEqual(text, [], cl.label)
                self.assertEqual(len(cl.records), 1, cl.label)
                continue
            self.assertEqual(nodes[0].records[0], 0)
            self.assertEqual(nodes[0].lines[0], 0)
            for before, after in zip(nodes, nodes[1:]):
                self.assertEqual(before.records[1], after.records[0], cl.label)
                self.assertEqual(before.lines[1], after.lines[0], cl.label)
            if nodes[0].kind == explore.RAW_LIST:
                self.assertEqual(nodes[0].records, (0, len(cl.records)))
                continue
            self.assertEqual(nodes[-1].lines[1], len(text), cl.label)
            self.assertEqual(nodes[-1].records[1] + 1, len(cl.records), cl.label)    # the list's own empty last record
        self.assertGreater(count, 10)

    def test_a_node_starts_at_its_own_line_and_its_own_first_record(self):
        for cl, nodes, text in self.lists():
            if not nodes or nodes[0].kind == explore.RAW_LIST:
                continue
            for node in all_nodes(nodes):
                self.assertEqual(node.title, explore._short(text[node.lines[0]].strip()), cl.label)
                self.assertNotEqual(cl.records[node.records[0]].code, 0, cl.label)      # never starts on an empty record
                if node.kind == explore.BLOCK:
                    self.assertIn(cl.records[node.records[1] - 1].code, CLOSERS, cl.label)

    def test_children_lie_inside_their_parent(self):
        for cl, nodes, text in self.lists():
            for node in all_nodes(nodes):
                for child in node.children:
                    self.assertTrue(node.records[0] < child.records[0] and child.records[1] < node.records[1], cl.label)
                    self.assertTrue(node.lines[0] < child.lines[0] and child.lines[1] <= node.lines[1], cl.label)

    def test_the_corpus_has_blocks_sections_and_raw_commands(self):
        kinds = set()
        for cl, nodes, text in self.lists():
            kinds |= {n.kind for n in all_nodes(nodes)} | {"raw" for n in all_nodes(nodes) if n.raw}
        self.assertTrue({explore.BLOCK, explore.SECTION, explore.COMMAND, "raw"} <= kinds, kinds)


class InspectTests(unittest.TestCase):
    def test_the_records_and_the_text_of_a_node(self):
        files = project_data()
        walk = walk_files(files)
        cl = next(cl for cl in walk.lists if cl.file == "Map001.json" and cl.path[-2:-1] == (0,) and cl.path[1] == 1)
        route = next(n for n in all_nodes(explore.list_nodes(files, cl)) if n.title.startswith("set movement route"))
        info = explore.inspect(files, walk, route)
        self.assertEqual([r["code"] for r in info.records], [205, 505, 505])
        self.assertEqual(info.text[0].strip(), route.title)
        self.assertEqual(info.text[-1].strip(), "end route")
        self.assertIn(("understood", "yes"), info.properties)
        info.records[0]["parameters"][0] = 99                       # a copy: the project's data is not touched
        original = files["Map001.json"]["events"][1]["pages"][0]["list"][route.records[0]]
        self.assertEqual(original["code"], 205)
        self.assertNotEqual(original["parameters"][0], 99)

    def test_a_raw_list_is_one_raw_node(self):
        files = project_data()
        files["Map001.json"]["events"][1]["pages"][1]["list"] = [{"code": 121, "indent": 0, "parameters": [1, 1, 0]},
                                                                  "oops", command(0, [])]
        walk = walk_files(files)
        cl = next(cl for cl in walk.lists if cl.file == "Map001.json" and cl.path[:4] == ("events", 1, "pages", 1))
        (node,) = explore.list_nodes(files, cl)
        self.assertEqual((node.kind, node.raw), (explore.RAW_LIST, True))
        info = explore.inspect(files, walk, node)
        self.assertEqual(info.text[0], "raw list")
        self.assertEqual(node.records, (0, 3))                       # the entry that is no command counts
        self.assertEqual([r if isinstance(r, str) else r["code"] for r in info.records], [121, "oops", 0])
        page = explore.build_tree(files, walk)[1].children[0].children[1]
        self.assertEqual((page.summary, page.records), ("3 records", (0, 3)))

    def test_a_section_that_is_written_raw_is_marked(self):
        files = project_data()
        files["Map001.json"]["events"][1]["pages"][1]["list"] = [
            command(102, [["A"], -1, 0, 2, 0]), {"code": 402, "indent": 0, "parameters": [0, "B"]},
            command(0, [], 1), command(404, []), command(0, [])]
        walk = walk_files(files)
        cl = next(cl for cl in walk.lists if cl.file == "Map001.json" and cl.path[:4] == ("events", 1, "pages", 1))
        (block,) = explore.list_nodes(files, cl)
        (section,) = block.children
        self.assertEqual((section.kind, section.raw), (explore.SECTION, True))
        self.assertEqual(explore.inspect(files, walk, section).properties[-1], ("understood", "no, kept exactly as the file has it"))

    def test_a_file_node_has_no_records(self):
        files = project_data()
        walk = walk_files(files)
        info = explore.inspect(files, walk, explore.build_tree(files, walk)[0])
        self.assertEqual((info.records, info.text), ((), ()))


class CommandLineTests(unittest.TestCase):
    def run_cli(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.folder = write_project(Path(self.tmp.name) / "data", project_data())
        self.before = {p.name: p.read_bytes() for p in self.folder.glob("*.json")}

    def test_the_tree_and_the_commands(self):
        code, out, err = self.run_cli("explore", str(self.folder))
        self.assertEqual((code, err), (0, ""))
        self.assertIn("  event 1 (Innkeeper)  (2 pages, 10 records)", out)
        code, out, err = self.run_cli("explore", str(self.folder), "--file", "Map001.json", "--event", "1", "--page", "1",
                                      "--commands")
        self.assertEqual(code, 0)
        self.assertIn("records 1-7 · text 1-7 · if variable 4 >= 10", out)
        self.assertIn("\n    records 2 · text 2 · set variable 4 = game data", out)

    def test_plain_refusals(self):
        for argv, words in ((("--event", "1"), "--event and --page need --file"),
                            (("--file", "Map001.json", "--page", "1"), "--page needs --event"),
                            (("--commands",), "add --file"),
                            (("--file", "Map001.json", "--event", "9"), "There is no event 9")):
            code, out, err = self.run_cli("explore", str(self.folder), *argv)
            self.assertEqual(code, 2)
            self.assertIn(words, err)

    def test_an_empty_project_says_what_to_do(self):
        for name in ("Map001.json", "CommonEvents.json", "Troops.json"):
            (self.folder / name).unlink()
        code, out, err = self.run_cli("explore", str(self.folder))
        self.assertEqual(code, 0)
        self.assertIn("There are no events with commands here yet", out)

    def test_it_changes_nothing(self):
        self.run_cli("explore", str(self.folder), "--file", "Map001.json", "--commands")
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.glob("*.json")}, self.before)


if __name__ == "__main__":
    unittest.main()
