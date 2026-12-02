import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import blocks  # noqa: E402
from rpg_story_adjuster.commands import table  # noqa: E402
from rpg_story_adjuster.model import Record  # noqa: E402


def records(*rows):
    """(code, indent, parameters) rows as Records; a row with two items has empty parameters."""
    return [Record(row[0], row[1], row[2] if len(row) > 2 else [], i, ("list", i)) for i, row in enumerate(rows)]


def as_dicts(recs):
    return [{"code": r.code, "indent": r.indent, "parameters": r.parameters} for r in recs]


BRANCH = records(
    (111, 0, [0, 5, 0]), (121, 1, [7, 7, 0]), (0, 1), (411, 0), (121, 1, [7, 7, 1]), (0, 1), (412, 0), (0, 0))
BRANCH_EMPTY = records((111, 0, [0, 5, 0]), (0, 1), (412, 0), (0, 0))
NESTED = records(
    (111, 0, [0, 5, 0]),
    (112, 1), (111, 2, [0, 6, 0]), (113, 3), (0, 3), (412, 2), (0, 2), (413, 1),
    (0, 1), (412, 0), (0, 0))
CHOICES = records(
    (102, 0, [["Yes", "No"], -2, 0, 2, 0]),
    (402, 0, [0, "Yes"]), (101, 1, ["", 0, 0, 2, ""]), (401, 1, ["Hi"]), (401, 1, ["there"]), (0, 1),
    (402, 0, [1, "No"]), (0, 1),
    (403, 0), (0, 1),
    (404, 0), (0, 0))
BATTLE = records(
    (301, 0, [0, 1, True, True]),
    (601, 0), (0, 1), (602, 0), (121, 1, [3, 3, 0]), (0, 1), (603, 0), (0, 1), (604, 0), (0, 0))
BATTLE_PLAIN = records((301, 0, [0, 1, False, False]), (0, 0))
CONTINUED = records(
    (108, 0, ["a"]), (408, 0, ["b"]), (355, 0, ["x = 1;"]), (655, 0, ["y = 2;"]),
    (205, 0, [-1, {"list": [], "repeat": False}]), (505, 0, [{"code": 16}]), (0, 0))
EMPTY = records((0, 0))


class LiftLowerTests(unittest.TestCase):
    def test_every_kind_of_list_comes_back_exactly(self):
        for name, recs in (("branch", BRANCH), ("empty branch", BRANCH_EMPTY), ("nested", NESTED),
                           ("choices", CHOICES), ("battle", BATTLE), ("battle plain", BATTLE_PLAIN),
                           ("continued", CONTINUED), ("empty", EMPTY)):
            with self.subTest(name):
                lifted = blocks.lift(recs)
                self.assertFalse(lifted.raw)
                self.assertEqual(blocks.lower(lifted), as_dicts(recs))

    def test_the_tree_has_the_shape_of_the_rules(self):
        (branch,) = blocks.lift(BRANCH).nodes
        self.assertEqual((branch.code, [s.code for s in branch.sections]), (111, [411]))
        self.assertEqual(len(branch.head), 1)
        (choices,) = blocks.lift(CHOICES).nodes
        self.assertEqual([s.code for s in choices.sections], [402, 402, 403])
        text = choices.sections[0].body[0]
        self.assertEqual((text.code, text.continuation), (101, (["Hi"], ["there"])))
        (battle,) = blocks.lift(BATTLE).nodes
        self.assertEqual([s.code for s in battle.sections], [601, 602, 603])
        (plain,) = blocks.lift(BATTLE_PLAIN).nodes
        self.assertIsInstance(plain, blocks.Command)             # no branches: not a block
        outer = blocks.lift(NESTED).nodes[0]
        self.assertEqual(outer.head[0].code, 112)
        self.assertEqual(outer.head[0].head[0].code, 111)

    def test_indent_is_derived_not_stored(self):
        lifted = blocks.lift(BRANCH)
        for node in lifted.nodes:
            self.assertFalse(hasattr(node, "indent"))
        moved = blocks.lower(lifted)
        self.assertEqual([r["indent"] for r in moved], [r.indent for r in BRANCH])

    def test_unknown_commands_are_raw_nodes_with_their_own_indent(self):
        recs = records((9999, 0, ["plugin", {"a": [1, 2]}]), (111, 0, [0, 5, 0]), (9998, 1, None), (0, 1),
                       (412, 0), (0, 0))
        lifted = blocks.lift(recs)
        self.assertFalse(lifted.raw)
        self.assertEqual(lifted.nodes[0], blocks.Raw(9999, 0, ["plugin", {"a": [1, 2]}]))
        self.assertEqual(lifted.nodes[1].head[0], blocks.Raw(9998, 1, None))
        expected = as_dicts(recs)
        expected[2] = {"code": 9998, "indent": 1}                # no "parameters" key stays absent
        self.assertEqual(blocks.lower(lifted), expected)

    def test_a_list_of_only_raw_nodes_is_fine(self):
        recs = records((9001, 0, [1]), (9002, 0, [2]), (0, 0))
        lifted = blocks.lift(recs)
        self.assertEqual([type(n) for n in lifted.nodes], [blocks.Raw, blocks.Raw])
        self.assertEqual(blocks.lower(lifted), as_dicts(recs))


class FallbackTests(unittest.TestCase):
    """A list that does not follow the rules is kept raw, whole and exactly, never repaired."""

    BAD = {
        "no closing line": records((121, 0, [1, 1, 0])),
        "records after the closing line": records((0, 0), (121, 0, [1, 1, 0])),
        "a missing end": records((111, 0, [0, 5, 0]), (0, 1), (0, 0)),
        "a wrong indent": records((121, 0, [1, 1, 0]), (121, 2, [2, 2, 0]), (0, 0)),
        "a body without its empty line": records((111, 0, [0, 5, 0]), (121, 1, [1, 1, 0]), (412, 0), (0, 0)),
        "a stray continuation": records((401, 0, ["x"]), (0, 0)),
        "a stray end": records((412, 0), (0, 0)),
        "battle branches missing": records((301, 0, [0, 1, True, True]), (601, 0), (0, 1), (604, 0), (0, 0)),
        "branches of a battle that has none": records((301, 0, [0, 1, False, False]), (601, 0), (0, 1), (604, 0), (0, 0)),
        "choices with a missing answer": records((102, 0, [["a", "b"], -1]), (402, 0, [0, "a"]), (0, 1),
                                                 (404, 0), (0, 0)),
        "an empty line that is not the end": records((121, 0, [1, 1, 0]), (0, 0), (121, 0, [1, 1, 0]), (0, 0)),
        "an empty line with parameters": records((121, 0, [1, 1, 0]), (0, 0, [5])),
    }

    def test_each_one_is_raw_and_lowers_to_what_it_was(self):
        for name, recs in self.BAD.items():
            with self.subTest(name):
                lifted = blocks.lift(recs)
                self.assertTrue(lifted.raw)
                self.assertTrue(all(isinstance(n, blocks.Raw) for n in lifted.nodes))
                self.assertEqual(len(lifted.nodes), len(recs))
                self.assertEqual(blocks.lower(lifted), as_dicts(recs))

    def test_an_empty_list_is_raw_too(self):
        lifted = blocks.lift([])
        self.assertTrue(lifted.raw)
        self.assertEqual(blocks.lower(lifted), [])

    def test_odd_parameters_never_raise(self):
        for params in (None, [], "x", [[], 5], [["a"], None], {"a": 1}):
            with self.subTest(params=params):
                recs = records((102, 0, params), (0, 0)) if params is not None else \
                    [Record(102, 0, None, 0, ()), Record(0, 0, [], 1, ())]
                lifted = blocks.lift(recs)
                self.assertEqual(len(blocks.lower(lifted)), 2)


class RuleTests(unittest.TestCase):
    def test_block_rules_depend_on_the_parameters(self):
        self.assertEqual(table.block_rule(111, [0, 1, 0]).closer, 412)
        self.assertTrue(table.block_rule(111, [0, 1, 0]).sections[0].optional)
        self.assertEqual(table.block_rule(112, []).closer, 413)
        self.assertIsNone(table.block_rule(113, []))
        self.assertIsNone(table.block_rule(301, [0, 1, False, False]))
        self.assertIsNone(table.block_rule(301, [0, 1, 0, 0]))              # 0 is not false: not a flag
        self.assertEqual([s.code for s in table.block_rule(301, [0, 1, True, False]).sections], [601, 602])
        self.assertEqual([s.code for s in table.block_rule(301, [0, 1, False, True]).sections], [601, 603])
        self.assertEqual([s.code for s in table.block_rule(301, [0, 1, True, True]).sections], [601, 602, 603])
        self.assertEqual([s.code for s in table.block_rule(102, [["a", "b", "c"], -1]).sections], [402] * 3)
        self.assertEqual([s.code for s in table.block_rule(102, [["a"], -2]).sections], [402, 403])
        self.assertIsNone(table.block_rule(102, "x"))
        self.assertIsNone(table.block_rule(111, None))

    def test_every_code_the_rules_name_is_known_to_the_table(self):
        names = set(table.CONTINUATIONS.values()) | set(table.CONTINUATIONS)
        for rule in (table.block_rule(111, [0]), table.block_rule(112, []), table.block_rule(102, [["a"], -2]),
                     table.block_rule(301, [0, 1, True, True])):
            names |= {s.code for s in rule.sections} | {rule.closer}
        for code in names:
            self.assertNotEqual(table.coverage_of(code), "unknown", code)


class ProjectTests(unittest.TestCase):
    def test_every_list_of_the_sample_project_comes_back_exactly(self):
        import tempfile
        from rpg_story_adjuster.project import read_snapshot
        from tests.fixtures import write_project
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data")
            lists = [cl for cl in read_snapshot(folder).walk.lists if cl.kind == "commands"]
        self.assertTrue(lists)
        for cl in lists:
            with self.subTest(cl.label):
                self.assertEqual(blocks.lower(blocks.lift(cl.records)), as_dicts(cl.records))


if __name__ == "__main__":
    unittest.main()
