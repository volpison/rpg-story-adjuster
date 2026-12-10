import json
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.apply import APPLIED, apply_plan, backups_folder, undo_operation  # noqa: E402
from rpg_story_adjuster.patch import patch_lists  # noqa: E402
from rpg_story_adjuster.plan import _pieces, make_plan  # noqa: E402
from rpg_story_adjuster.report import render_plan  # noqa: E402
from rpg_story_adjuster.scan import SWITCH, VARIABLE, scan  # noqa: E402
from rpg_story_adjuster.project import read_snapshot  # noqa: E402
from tests.fixtures import command, project_data  # noqa: E402
from tests.test_apply import WHEN, Base, files_of, plan_for  # noqa: E402
from tests.test_scan import walk_of  # noqa: E402

S, V = "switch", "variable"


def new_list(plan, file="Map001.json"):
    (patch,) = plan.patches[file]
    return patch.new


def ids_in_order(commands, code):
    """The IDs a list of Control Switches / Variables commands sets, in the order the game sets them."""
    out = []
    for c in commands:
        if c["code"] == code:
            first, last = c["parameters"][:2]
            out.extend(range(first, last + 1))
    return out


class PlanTests(unittest.TestCase):
    def test_a_range_is_split_around_the_moved_id(self):
        plan = make_plan(walk_of(command(121, [5, 15, 1], 2), command(111, [0, 10, 0])), [(S, 10, 47)])
        self.assertTrue(plan.ok)
        self.assertEqual([(s.first, s.last, s.pieces, s.moves) for s in plan.splits],
                         [(5, 15, ((5, 9), (47, 47), (11, 15)), ((10, 47),))])
        self.assertEqual(new_list(plan)[:4], [command(121, [5, 9, 1], 2), command(121, [47, 47, 1], 2),
                                              command(121, [11, 15, 1], 2), command(111, [0, 47, 0])])
        self.assertEqual(plan.left, ())
        self.assertFalse(plan.needs_confirmation)

    def test_the_new_commands_keep_the_indent_and_every_key_in_order(self):
        odd = {"code": 121, "indent": 3, "parameters": [5, 15, 0], "extra": "x"}
        plan = make_plan(walk_of(odd), [(S, 10, 47)])
        for part in new_list(plan)[:3]:
            self.assertEqual(list(part), ["code", "indent", "parameters", "extra"])
            self.assertEqual((part["indent"], part["extra"], part["parameters"][2]), (3, "x", 0))

    def test_the_edges_of_a_range(self):
        for old, pieces in ((10, ((47, 47), (11, 15))), (15, ((10, 14), (47, 47))), (12, ((10, 11), (47, 47), (13, 15)))):
            plan = make_plan(walk_of(command(121, [10, 15, 1])), [(S, old, 47)])
            self.assertEqual(plan.splits[0].pieces, pieces)

    def test_two_moved_numbers_in_one_range(self):
        plan = make_plan(walk_of(command(121, [10, 15, 1])), [(S, 12, 99), (S, 13, 98)])
        self.assertEqual(len(plan.splits), 1)
        self.assertEqual(plan.splits[0].pieces, ((10, 11), (99, 99), (98, 98), (14, 15)))
        self.assertEqual(len(new_list(plan)), 5)

    def test_a_swap_inside_one_range_is_allowed(self):
        plan = make_plan(walk_of(command(121, [10, 15, 1])), [(S, 12, 13), (S, 13, 12)])
        self.assertTrue(plan.ok, plan.conflicts)
        self.assertEqual(plan.splits[0].pieces, ((10, 11), (13, 13), (12, 12), (14, 15)))

    def test_a_range_that_contains_a_new_number_that_stays_still_blocks_it(self):
        plan = make_plan(walk_of(command(121, [10, 10, 0]), command(121, [40, 50, 1])), [(S, 10, 47)])
        self.assertIn("1 range that contains it", plan.conflicts[0])

    def test_variables_keep_their_other_parameters(self):
        plan = make_plan(walk_of(command(122, [10, 15, 1, 0, 5], 1)), [(V, 12, 99)])
        self.assertEqual(new_list(plan)[:3], [command(122, [10, 11, 1, 0, 5], 1), command(122, [99, 99, 1, 0, 5], 1),
                                              command(122, [13, 15, 1, 0, 5], 1)])

    def test_game_data_operands_are_copied_unchanged(self):
        plan = make_plan(walk_of(command(122, [10, 15, 0, 3, 0, 17, 0])), [(V, 12, 99)])
        self.assertEqual([c["parameters"][2:] for c in new_list(plan)[:3]], [[0, 3, 0, 17, 0]] * 3)

    def test_an_operand_that_is_read_once_is_not_split_when_that_would_change_it(self):
        # the game reads the operand ONCE for the whole range: a random number, a script, or a variable that
        # the range itself sets would give other values after a split
        for operand, why in (([2, 1, 6], "random"), ([4, "a.b"], "script"), ([1, 5], "operand is a variable"),
                             ([1, 12], "operand is a variable")):
            plan = make_plan(walk_of(command(122, [5, 15, 0] + operand)), [(V, 12, 47)])
            self.assertEqual((plan.splits, plan.patches), ((), {}), operand)
            self.assertEqual([(l.category, l.old) for l in plan.left], [("range", 12)], operand)
            self.assertIn(why, plan.left[0].detail)
            self.assertTrue(plan.needs_confirmation)

    def test_the_operand_of_the_examples_in_review(self):
        for parameters in ([5, 15, 1, 1, 5], [5, 15, 0, 1, 10]):
            plan = make_plan(walk_of(command(122, parameters)), [(V, 10, 47)])
            self.assertEqual(plan.splits, (), parameters)

    def test_an_operand_outside_the_range_is_copied_and_may_move(self):
        plan = make_plan(walk_of(command(122, [10, 15, 0, 1, 40])), [(V, 12, 99), (V, 40, 41)])
        self.assertEqual([c["parameters"] for c in new_list(plan)[:3]],
                         [[10, 11, 0, 1, 41], [99, 99, 0, 1, 41], [13, 15, 0, 1, 41]])
        self.assertEqual(plan.splits[0].copies, ((40, 2),))

    def test_a_destination_range_that_cannot_be_split_stays_a_conflict(self):
        # [None, range 5..15, if switch 30, end]: the None cannot be read, so the list cannot be rebuilt
        page = {"conditions": {}, "moveRoute": {"list": [{"code": 0, "parameters": []}]},
                "list": [None, command(121, [5, 15, 1]), command(111, [0, 30, 0]), command(0, [])]}
        from rpg_story_adjuster.walker import walk_files
        walk = walk_files({"Map001.json": {"events": [None, {"id": 1, "name": "E", "pages": [page]}]}})
        plan = make_plan(walk, [(S, 30, 10), (S, 10, 47)])
        self.assertFalse(plan.ok)
        self.assertIn("cannot be split", plan.conflicts[0])

    def test_a_list_that_ends_with_something_unreadable_is_not_rebuilt(self):
        page = {"conditions": {}, "moveRoute": {"list": [{"code": 0, "parameters": []}]},
                "list": [command(121, [5, 15, 1]), command(111, [0, 10, 0]), command(0, []), None]}
        from rpg_story_adjuster.walker import walk_files
        walk = walk_files({"Map001.json": {"events": [None, {"id": 1, "name": "E", "pages": [page]}]}})
        plan = make_plan(walk, [(S, 10, 47)])
        self.assertEqual((plan.splits, plan.patches), ((), {}))
        self.assertEqual(len(plan.changes), 1)                 # the condition is still edited, by itself
        self.assertEqual([l.category for l in plan.left], ["range"])

    def test_edits_in_the_same_list_are_folded_into_the_new_list(self):
        plan = make_plan(walk_of(command(121, [5, 15, 1]), command(111, [0, 10, 0])), [(S, 10, 47)])
        self.assertEqual(len(plan.changes), 1)
        self.assertEqual(plan.int_changes, ())
        other = make_plan(walk_of(command(121, [5, 15, 1]),
                                  extra={"Troops.json": [None, {"id": 1, "name": "T", "members": [], "pages": [
                                      {"conditions": {"switchValid": True, "switchId": 10}, "span": 0,
                                       "list": [command(0, [])]}]}]}), [(S, 10, 47)])
        self.assertEqual([c.file for c in other.int_changes], ["Troops.json"])
        self.assertEqual(sorted(other.files), ["Map001.json", "Troops.json"])

    def test_a_range_alone_is_a_change_and_not_a_warning(self):
        plan = make_plan(walk_of(command(121, [5, 15, 1])), [(S, 10, 47)])
        self.assertEqual((plan.changes, plan.warnings), ((), ()))
        self.assertEqual(len(plan.splits), 1)

    def test_the_preview_says_what_the_range_becomes(self):
        text = "\n".join(render_plan(make_plan(walk_of(command(121, [5, 15, 1])), [(S, 10, 47)])))
        self.assertIn("1 range of IDs would be split into several commands", text)
        self.assertIn("Control Switches: IDs 5 to 15 become 5 to 9, 47 (was 10), 11 to 15", text)
        self.assertNotIn("No numbers would change", text)

    def test_the_ids_set_stay_the_same_and_in_the_same_order(self):
        rng = random.Random(7)
        for _ in range(300):
            first = rng.randint(1, 20)
            last = first + rng.randint(1, 12)
            olds = rng.sample(range(first, last + 1), rng.randint(1, min(4, last - first + 1)))
            fresh = rng.sample(range(100, 140), len(olds))
            moves = dict(zip(olds, fresh))
            pieces = _pieces(first, last, moves)
            got = [i for a, b in pieces for i in range(a, b + 1)]
            self.assertEqual(got, [moves.get(i, i) for i in range(first, last + 1)])
            self.assertTrue(all(a <= b for a, b in pieces))

    def test_the_new_list_is_accepted_by_the_list_patcher(self):
        data = project_data()
        data["Troops.json"][1]["pages"][0]["list"] = [command(121, [1, 9, 1]), command(0, [])]
        from tests.fixtures import write_project
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            folder = write_project(Path(tmp) / "data", data)
            plan = plan_for(folder, (S, 5, 90))
            raw = (folder / "Troops.json").read_bytes()
            out = patch_lists(raw, list(plan.patches["Troops.json"]))
            page = json.loads(out)[1]["pages"][0]["list"]
            self.assertEqual([c["parameters"] for c in page[:4]], [[1, 4, 1], [90, 90, 1], [6, 9, 1], []])


class ApplyTests(Base):
    def data(self):
        data = project_data()
        data["Troops.json"][1]["pages"][0]["list"] = [command(121, [1, 9, 1]), command(122, [4, 9, 0, 0, 3]),
                                                       command(0, [])]
        return data

    def test_apply_splits_the_range_and_undo_puts_it_back(self):
        plan = plan_for(self.folder, (S, 5, 90))
        self.assertEqual(len(plan.splits), 1)
        result = apply_plan(self.folder, plan, now=WHEN)
        self.assertEqual((result["files"], result["splits"]), (["Troops.json"], 1))
        after = files_of(self.folder)
        self.assertEqual({k for k in after if after[k] != self.before[k]}, {"Troops.json"})
        page = json.loads(after["Troops.json"])[1]["pages"][0]["list"]
        self.assertEqual(ids_in_order(page, 121), [1, 2, 3, 4, 90, 6, 7, 8, 9])
        self.assertEqual(ids_in_order(page, 122), [4, 5, 6, 7, 8, 9])         # variables are another kind: untouched
        again = read_snapshot(self.folder)
        self.assertEqual((len(scan(again.walk, SWITCH, 5).ranges), len(scan(again.walk, SWITCH, 5).hits)), (0, 0))
        self.assertEqual(sum(len(h.slots) for h in scan(again.walk, SWITCH, 90).hits), 2)
        manifest = json.loads((backups_folder(self.folder) / result["operation"] / "manifest.json")
                              .read_text(encoding="utf-8"))
        self.assertEqual((manifest["status"], manifest["schema_version"], manifest["splits"]), (APPLIED, 1, 1))
        undo_operation(self.folder, result["operation"])
        self.nothing_changed()

    def test_a_swap_inside_a_range_applies_and_checks_clean(self):
        plan = plan_for(self.folder, (S, 5, 6), (S, 6, 5))
        self.assertTrue(plan.ok, plan.conflicts)
        apply_plan(self.folder, plan, now=WHEN)
        page = json.loads((self.folder / "Troops.json").read_bytes())[1]["pages"][0]["list"]
        self.assertEqual(ids_in_order(page, 121), [1, 2, 3, 4, 6, 5, 7, 8, 9])

    def test_a_variable_range_with_an_operand_applies(self):
        plan = plan_for(self.folder, (V, 6, 80))
        apply_plan(self.folder, plan, now=WHEN)
        page = json.loads((self.folder / "Troops.json").read_bytes())[1]["pages"][0]["list"]
        self.assertEqual(ids_in_order(page, 122), [4, 5, 80, 7, 8, 9])
        self.assertTrue(all(c["parameters"][2:] == [0, 0, 3] for c in page if c["code"] == 122))

    def test_an_operand_that_moves_with_the_split_passes_the_check_after_writing(self):
        data = self.data()
        data["Troops.json"][1]["pages"][0]["list"] = [command(122, [10, 15, 0, 1, 40]), command(0, [])]
        from tests.fixtures import write_project
        import shutil
        shutil.rmtree(self.folder)
        write_project(self.folder, data)
        plan = plan_for(self.folder, (V, 12, 99), (V, 40, 41))
        result = apply_plan(self.folder, plan, now=WHEN)
        page = json.loads((self.folder / "Troops.json").read_bytes())[1]["pages"][0]["list"]
        self.assertEqual([c["parameters"] for c in page[:3]], [[10, 11, 0, 1, 41], [99, 99, 0, 1, 41], [13, 15, 0, 1, 41]])
        self.assertEqual(result["splits"], 1)

    def test_a_changed_file_still_stops_a_split_plan(self):
        plan = plan_for(self.folder, (S, 5, 90))
        (self.folder / "Troops.json").write_bytes(self.before["Troops.json"] + b" ")
        from rpg_story_adjuster.apply import ApplyError
        with self.assertRaises(ApplyError):
            apply_plan(self.folder, plan, now=WHEN)


if __name__ == "__main__":
    unittest.main()
