import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import textverify  # noqa: E402
from rpg_story_adjuster.apply import (APPLIED, ROLLED_BACK, UNDONE, ApplyError, NothingToApply,  # noqa: E402
                                      apply_text_plan, backups_folder, list_operations, undo_operation)
from rpg_story_adjuster.jsonio import WriteError, write_atomic  # noqa: E402
from rpg_story_adjuster.printer import print_file  # noqa: E402
from rpg_story_adjuster.textplan import make_text_plan  # noqa: E402
from tests import corpus  # noqa: E402
from tests.fixtures import command  # noqa: E402
from tests.test_cli import run  # noqa: E402
from tests.test_text_plan import Base, files_of  # noqa: E402

WHEN = datetime(2026, 12, 7, 9, 30, 0)


def add_switch(value):
    value["events"][2]["pages"][0]["list"].insert(0, command(121, [9, 9, 0]))


def add_variable(value):
    value[1]["list"].insert(0, command(122, [4, 4, 0, 0, 7]))


class ApplyTextBase(Base):
    def one_file(self):
        """A text that changes one list of Map001.json."""
        return [self.write("Map001.json", self.edited("Map001.json", add_switch))]

    def two_files(self):
        return self.one_file() + [self.write("CommonEvents.json", self.edited("CommonEvents.json", add_variable))]

    def apply(self, paths, **kwargs):
        plan = self.plan(*paths)
        self.assertTrue(plan.ok, plan.refusals)
        return apply_text_plan(self.folder, plan, now=WHEN, **kwargs)


class ApplyTests(ApplyTextBase):
    def test_apply_changes_only_the_named_list_and_makes_a_backup(self):
        result = self.apply(self.one_file())
        after = files_of(self.folder)
        self.assertEqual((result["files"], result["lists"]), (["Map001.json"], 1))
        self.assertEqual({k for k in after if after[k] != self.before[k]}, {"Map001.json"})
        changed = json.loads(after["Map001.json"])
        expected = json.loads(self.before["Map001.json"])
        add_switch(expected)
        self.assertEqual(changed, expected)
        backup = backups_folder(self.folder) / result["operation"]
        self.assertEqual((backup / "Map001.json").read_bytes(), self.before["Map001.json"])
        self.assertEqual(sorted(p.name for p in backup.iterdir()), ["Map001.json", "manifest.json"])

    def test_the_manifest_says_what_kind_of_operation_it_was_and_needs_a_reader_that_knows_it(self):
        result = self.apply(self.two_files())
        manifest = json.loads((result["folder"] / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["kind"], manifest["schema_version"], manifest["min_reader_version"],
                          manifest["status"], manifest["lists"]), ("text", 2, 2, APPLIED, 2))
        self.assertEqual(manifest["lists_per_file"], {"CommonEvents.json": 1, "Map001.json": 1})
        self.assertNotIn(str(self.texts), json.dumps(manifest))            # no local path of the text in the project

    def test_files_and_lists_the_text_leaves_out_stay_byte_for_byte(self):
        self.apply(self.two_files())
        after = files_of(self.folder)
        self.assertEqual(after["Troops.json"], self.before["Troops.json"])
        self.assertEqual(after["System.json"], self.before["System.json"])
        before_map, after_map = json.loads(self.before["Map001.json"]), json.loads(after["Map001.json"])
        self.assertEqual(before_map["events"][1], after_map["events"][1])      # event 1 was not in the change

    def test_the_text_is_old_after_an_apply_and_cannot_be_applied_twice(self):
        paths = self.one_file()
        self.apply(paths)
        again = self.plan(*paths)
        self.assertFalse(again.ok)
        self.assertIn("has changed since", " ".join(again.refusals))

    def test_a_fresh_print_of_the_new_project_changes_nothing(self):
        self.apply(self.two_files())
        for name in ("Map001.json", "CommonEvents.json"):
            value = json.loads((self.folder / name).read_bytes())
            self.write(name, print_file(name, value))
        self.assertTrue(self.plan(self.texts / "Map001.rpgsa", self.texts / "CommonEvents.rpgsa").nothing_to_change)

    def test_text_that_changes_nothing_writes_nothing_and_makes_no_backup(self):
        paths = [self.write("Map001.json", self.printed("Map001.json"))]
        with self.assertRaises(NothingToApply):
            apply_text_plan(self.folder, self.plan(*paths), now=WHEN)
        self.assertProjectUnchanged()
        self.assertFalse(backups_folder(self.folder).exists())

    def test_a_refused_plan_writes_nothing(self):
        text = self.edited("Map001.json", add_switch).replace('event 3 ""', 'event 8 ""')
        plan = self.plan(self.write("Map001.json", text))
        with self.assertRaisesRegex(ApplyError, "cannot be applied"):
            apply_text_plan(self.folder, plan, now=WHEN)
        self.assertProjectUnchanged()
        self.assertFalse(backups_folder(self.folder).exists())

    def test_the_corpus_with_every_shape_applies_and_checks(self):
        folder = corpus.write_corpus(self.root / "corpus" / "data")
        before = files_of(folder)
        data = corpus.project_data()
        text_dir = self.root / "corpus_text"
        text_dir.mkdir()
        edited_data = json.loads(json.dumps(data))
        edited_data["CommonEvents.json"][1]["list"].insert(0, command(121, [3, 3, 0]))
        lines = print_file("CommonEvents.json", edited_data["CommonEvents.json"]).split("\n")
        lines[1] = print_file("CommonEvents.json", data["CommonEvents.json"]).split("\n")[1]
        (text_dir / "CommonEvents.rpgsa").write_text("\n".join(lines), encoding="utf-8")
        plan = make_text_plan(folder, [str(text_dir)])
        self.assertTrue(plan.ok, plan.refusals)
        result = apply_text_plan(folder, plan, now=WHEN)
        self.assertEqual(result["files"], ["CommonEvents.json"])
        undo_operation(folder)
        self.assertEqual(files_of(folder), before)


class ProblemsThatWereAlreadyThereTests(ApplyTextBase):
    def with_an_unreadable_entry(self):
        data = json.loads(json.dumps(self.data))
        data["Map001.json"]["events"][2]["pages"][0]["list"].insert(0, "bogus")   # not a command: skipped, reported
        from tests.fixtures import write_project
        write_project(self.folder, data)
        self.data = data
        self.before = files_of(self.folder)

    def test_a_command_added_before_an_unreadable_entry_is_not_a_new_problem(self):
        self.with_an_unreadable_entry()
        self.assertTrue(textverify.capture(self.folder).problems)             # the problem is there before
        path = self.write("Map001.json", self.edited(
            "Map001.json", lambda v: v["events"][2]["pages"][0]["list"].insert(0, command(121, [9, 9, 0]))))
        result = self.apply([path])                                           # the entry moved from 0 to 1
        self.assertEqual(result["files"], ["Map001.json"])

    def test_an_edit_that_swaps_the_unreadable_entry_for_another_is_rolled_back(self):
        self.with_an_unreadable_entry()
        path = self.write("Map001.json", self.edited(
            "Map001.json", lambda v: v["events"][2]["pages"][0]["list"].__setitem__(
                slice(0, 1), [command(121, [9, 9, 0]), None])))
        plan = self.plan(path)
        self.assertTrue(plan.ok, plan.refusals)
        with self.assertRaisesRegex(ApplyError, "(?s)check after writing failed.*read problems.*put back"):
            apply_text_plan(self.folder, plan, now=WHEN)
        for name, raw in self.before.items():
            self.assertEqual((self.folder / name).read_bytes(), raw, name)

    def test_replacing_the_unreadable_entry_by_a_different_one_is_a_new_problem(self):
        """"bogus" is replaced by a command and a `null` is added: the walker words both problems the same, so only
        what was there tells them apart."""
        self.with_an_unreadable_entry()
        before = textverify.capture(self.folder)
        data = json.loads(json.dumps(self.data))
        data["Map001.json"]["events"][2]["pages"][0]["list"][0:1] = [command(121, [9, 9, 0]), None]
        from tests.fixtures import write_project
        write_project(self.folder, data)
        after = textverify.capture(self.folder)
        self.assertEqual([k[:3] for k in after.problems], [k[:3] for k in before.problems])      # same words
        self.assertNotEqual(after.problems, before.problems)                                       # not the same entry

    def test_the_same_unreadable_entry_moved_is_the_same_problem(self):
        self.with_an_unreadable_entry()
        before = textverify.capture(self.folder)
        data = json.loads(json.dumps(self.data))
        data["Map001.json"]["events"][2]["pages"][0]["list"].insert(0, command(121, [9, 9, 0]))
        from tests.fixtures import write_project
        write_project(self.folder, data)
        self.assertEqual(textverify.capture(self.folder).problems, before.problems)

    def test_the_place_of_a_problem_ignores_the_position_in_a_list_and_nothing_else(self):
        from rpg_story_adjuster.model import Problem
        key = textverify._problem_key
        a = key(Problem("Map001.json", ("events", 2, "pages", 0, "list", 0), "is not a command, so it was skipped"))
        b = key(Problem("Map001.json", ("events", 2, "pages", 0, "list", 5), "is not a command, so it was skipped"))
        other_page = key(Problem("Map001.json", ("events", 2, "pages", 1, "list", 0), "is not a command, so it was skipped"))
        other_event = key(Problem("Map001.json", ("events", 1, "pages", 0, "list", 0), "is not a command, so it was skipped"))
        self.assertEqual(a, b)
        self.assertNotEqual(a, other_page)
        self.assertNotEqual(a, other_event)


class UndoTests(ApplyTextBase):
    def test_undo_puts_every_byte_back(self):
        self.apply(self.two_files())
        done = undo_operation(self.folder)
        self.assertEqual((done["status"], done["restored"]), (UNDONE, ["CommonEvents.json", "Map001.json"]))
        self.assertEqual(files_of(self.folder), self.before)
        for name, raw in self.before.items():
            self.assertEqual((self.folder / name).read_bytes(), raw, name)
        self.assertEqual([o["status"] for o in list_operations(self.folder)], [UNDONE])

    def test_after_undo_the_old_text_fits_again(self):
        paths = self.two_files()
        self.apply(paths)
        undo_operation(self.folder)
        self.assertTrue(self.plan(*paths).ok)

    def test_undo_refuses_when_a_file_changed_after_the_apply(self):
        self.apply(self.one_file())
        (self.folder / "Map001.json").write_bytes((self.folder / "Map001.json").read_bytes() + b" ")
        with self.assertRaisesRegex(ApplyError, "changed after the operation"):
            undo_operation(self.folder)

    def test_a_tool_that_does_not_know_text_operations_refuses_their_manifest(self):
        result = self.apply(self.one_file())
        path = result["folder"] / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(dict(manifest, min_reader_version=3)), encoding="utf-8")
        with self.assertRaisesRegex(ApplyError, "newer version"):
            undo_operation(self.folder)

    def test_an_older_renumbering_manifest_without_a_kind_is_still_undone(self):
        from rpg_story_adjuster.apply import apply_plan
        from tests.test_apply import plan_for
        result = apply_plan(self.folder, plan_for(self.folder, ("switch", 24, 90)), now=WHEN)
        path = result["folder"] / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((manifest["kind"], manifest["schema_version"], manifest["min_reader_version"]),
                         ("renumber", 1, 1))
        del manifest["kind"]
        path.write_text(json.dumps(manifest), encoding="utf-8")
        undo_operation(self.folder)
        self.assertProjectUnchanged()


class WhenSomethingGoesWrongTests(ApplyTextBase):
    def assertAllBack(self):
        for name, raw in self.before.items():
            self.assertEqual((self.folder / name).read_bytes(), raw, name)

    def test_a_write_that_fails_on_the_second_file_puts_the_first_back(self):
        calls = []

        def failing(path, data):
            calls.append(path.name)
            if len(calls) == 2:
                raise WriteError(f"{path.name} could not be written (disk full).")
            write_atomic(path, data)

        with self.assertRaisesRegex(ApplyError, "(?s)disk full.*put back as they were"):
            self.apply(self.two_files(), writer=failing)
        self.assertAllBack()
        self.assertEqual([o["status"] for o in list_operations(self.folder)], [ROLLED_BACK])

    def test_a_write_that_fails_on_the_first_file_leaves_everything_as_it_was(self):
        def failing(path, data):
            raise WriteError("the disk is not there")
        with self.assertRaisesRegex(ApplyError, "the disk is not there"):
            self.apply(self.two_files(), writer=failing)
        self.assertAllBack()

    def test_a_torn_write_is_restored_too(self):
        def torn(path, data):
            path.write_bytes(data[: len(data) // 2])
            raise WriteError("torn write")
        with self.assertRaisesRegex(ApplyError, "torn write"):
            self.apply(self.two_files(), writer=torn)
        self.assertAllBack()

    def test_a_file_saved_by_the_editor_between_two_writes_stops_the_apply(self):
        calls = []

        def editor_saves(path, data):
            calls.append(path.name)
            write_atomic(path, data)
            if len(calls) == 1:                                           # the editor saves the file still to come
                other = self.folder / ("Map001.json" if path.name == "CommonEvents.json" else "CommonEvents.json")
                other.write_bytes(other.read_bytes() + b" ")

        with self.assertRaisesRegex(ApplyError, "changed while the change was being applied"):
            self.apply(self.two_files(), writer=editor_saves)
        first = calls[0]
        self.assertEqual((self.folder / first).read_bytes(), self.before[first])      # the one written is back

    def test_a_change_nobody_planned_is_caught_by_the_check_and_rolled_back(self):
        def sneaky(path, data):
            write_atomic(path, data.replace(b"Innkeeper", b"Innkeeper2"))
        with self.assertRaisesRegex(ApplyError, "(?s)check after writing failed.*Map001.json.*put back"):
            self.apply(self.one_file(), writer=sneaky)
        self.assertAllBack()

    def test_a_patcher_that_writes_the_wrong_list_is_caught_by_the_lists_check(self):
        """If `patch_lists` ever had a bug that wrote consistent but wrong bytes, the checksum of what was written
        would still agree with the plan; only reading the lists back sees it."""
        from unittest import mock
        from rpg_story_adjuster import apply as apply_module
        real = apply_module.patch_lists

        def wrong(raw, patches):
            return real(raw, patches).replace(b"[9,9,0]", b"[8,8,0]")
        with mock.patch.object(apply_module, "patch_lists", wrong):
            with self.assertRaisesRegex(ApplyError, "(?s)check after writing failed.*does not say what the text said"
                                                    ".*put back"):
                self.apply(self.one_file())
        self.assertAllBack()

    def test_a_file_the_text_did_not_name_changing_is_caught(self):
        def sneaky(path, data):
            write_atomic(path, data)
            other = self.folder / "Troops.json"
            other.write_bytes(other.read_bytes() + b" ")
        with self.assertRaisesRegex(ApplyError, "(?s)check after writing failed.*Troops.json.*did not name it"):
            self.apply(self.one_file(), writer=sneaky)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])

    def test_a_file_that_appears_or_disappears_is_caught(self):
        def sneaky(path, data):
            write_atomic(path, data)
            (self.folder / "Map099.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ApplyError, "not the same as before"):
            self.apply(self.one_file(), writer=sneaky)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])

    def test_an_unchanged_but_named_file_that_gets_changed_is_caught(self):
        paths = self.one_file() + [self.write("Troops.json", self.printed("Troops.json"))]

        def sneaky(path, data):
            write_atomic(path, data)
            other = self.folder / "Troops.json"
            other.write_bytes(other.read_bytes() + b" ")
        with self.assertRaises(ApplyError):
            self.apply(paths, writer=sneaky)

    def test_a_project_that_cannot_be_read_before_writing_is_an_error_not_a_traceback(self):
        from unittest import mock
        plan = self.plan(*self.one_file())
        with mock.patch.object(textverify, "read_snapshot", side_effect=OSError("the disk is not there")):
            with self.assertRaisesRegex(ApplyError, "could not be read before anything was written.*Nothing was changed"):
                apply_text_plan(self.folder, plan, now=WHEN)
        self.assertAllBack()
        self.assertFalse(backups_folder(self.folder).exists())
        self.assertFalse((self.folder / ".story-adjuster" / "lock").exists())          # the lock was let go

    def test_a_lock_left_over_stops_the_apply_before_anything_is_written(self):
        (self.folder / ".story-adjuster").mkdir()
        (self.folder / ".story-adjuster" / "lock").write_text("x", encoding="utf-8")
        with self.assertRaisesRegex(ApplyError, "Another apply or undo"):
            self.apply(self.one_file())
        for name, raw in self.before.items():
            self.assertEqual((self.folder / name).read_bytes(), raw)

    def test_the_project_changing_after_the_plan_is_noticed(self):
        plan = self.plan(*self.one_file())
        (self.folder / "Map001.json").write_bytes((self.folder / "Map001.json").read_bytes() + b" ")
        with self.assertRaisesRegex(ApplyError, "changed after the plan was made"):
            apply_text_plan(self.folder, plan, now=WHEN)


class TheCheckItselfTests(ApplyTextBase):
    """`textverify` on its own: each part of the check sees what it should."""

    def planned(self):
        plan = self.plan(*self.one_file())
        return plan, plan.changes[0]

    def test_a_list_that_differs_from_the_text_is_seen(self):
        plan, change = self.planned()
        value = json.loads(self.before["Map001.json"])
        with self.assertRaisesRegex(textverify.CheckFailed, "does not say what the text said"):
            textverify._lists_equal_the_text("Map001.json", value, [change])

    def test_a_list_with_the_text_in_it_passes_both_parts(self):
        plan, change = self.planned()
        value = json.loads(self.before["Map001.json"])
        add_switch(value)
        textverify._lists_equal_the_text("Map001.json", value, [change])
        textverify._prints_and_reads_back("Map001.json", value, [change])

    def test_a_file_that_prints_to_something_else_is_seen(self):
        plan, change = self.planned()
        value = json.loads(self.before["Map001.json"])
        with self.assertRaisesRegex(textverify.CheckFailed, "does not give the text's list"):
            textverify._prints_and_reads_back("Map001.json", value, [change])

    def test_a_new_read_problem_is_seen(self):
        plan, change = self.planned()
        before = textverify.capture(self.folder)
        (self.folder / "Map002.json").write_bytes(b"{not json")
        with self.assertRaises(textverify.CheckFailed) as caught:
            textverify.verify_text_result(self.folder, plan, before, {})
        self.assertIn("not the same as before", str(caught.exception))


class CommandLineTests(ApplyTextBase):
    def test_apply_text_shows_the_changes_applies_and_says_how_to_undo(self):
        paths = self.two_files()
        code, out, err = run("apply-text", str(self.folder), *map(str, paths))
        self.assertEqual((code, err), (0, ""))
        self.assertNotIn("This is a preview", out)
        self.assertIn("2 command lists would change:", out)
        self.assertIn("Done: 2 command lists changed in 2 files (CommonEvents.json, Map001.json).", out)
        self.assertIn("Checked after writing", out)
        self.assertIn("undo", out)
        self.assertIn("out of date", out)
        self.assertNotEqual(files_of(self.folder), self.before)

    def test_undo_from_the_command_line_after_apply_text(self):
        run("apply-text", str(self.folder), *map(str, self.one_file()))
        code, out, _ = run("undo", str(self.folder))
        self.assertEqual(code, 0)
        self.assertIn("Undone", out)
        for name, raw in self.before.items():
            self.assertEqual((self.folder / name).read_bytes(), raw)

    def test_a_refusal_exits_1_and_says_nothing_was_written(self):
        text = self.edited("Map001.json", add_switch).replace('event 3 ""', 'event 8 ""')
        code, out, _ = run("apply-text", str(self.folder), str(self.write("Map001.json", text)))
        self.assertEqual(code, 1)
        self.assertIn("These texts cannot be applied:", out)
        self.assertIn("Nothing was written.", out)
        self.assertProjectUnchanged()

    def test_nothing_to_change_exits_0(self):
        path = self.write("Map001.json", self.printed("Map001.json"))
        code, out, _ = run("apply-text", str(self.folder), str(path))
        self.assertEqual(code, 0)
        self.assertIn("nothing to write", out)
        self.assertProjectUnchanged()

    def test_a_bad_project_or_path_exits_2(self):
        path = self.one_file()[0]
        self.assertEqual(run("apply-text", str(self.root), str(path))[0], 2)
        self.assertEqual(run("apply-text", str(self.folder), str(self.root / "missing.rpgsa"))[0], 2)
        self.assertProjectUnchanged()


if __name__ == "__main__":
    unittest.main()
