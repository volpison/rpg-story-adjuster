import hashlib
import json
import os
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.apply import (APPLIED, ROLLED_BACK, UNDONE, ApplyError, apply_plan,  # noqa: E402
                                      backups_folder, list_operations, undo_operation)
from rpg_story_adjuster import apply as apply_module  # noqa: E402
from rpg_story_adjuster.jsonio import WriteError, write_atomic  # noqa: E402
from rpg_story_adjuster.plan import make_plan  # noqa: E402
from rpg_story_adjuster.project import read_snapshot  # noqa: E402
from tests.fixtures import command, project_data, route_step, write_project  # noqa: E402

S, V = "switch", "variable"
WHEN = datetime(2026, 12, 1, 9, 30, 0)


def files_of(folder):
    return {p.name: p.read_bytes() for p in Path(folder).iterdir() if p.is_file()}


def plan_for(folder, *pairs):
    snap = read_snapshot(folder)
    return make_plan(snap.walk, list(pairs), snap.limits, snap.signatures)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.folder = write_project(self.root / "data", self.data())
        self.before = files_of(self.folder)

    def data(self):
        return project_data()

    def nothing_changed(self):
        self.assertEqual(files_of(self.folder), self.before)


class ApplyTests(Base):
    def test_apply_changes_only_the_planned_numbers_and_makes_a_backup(self):
        plan = plan_for(self.folder, (S, 24, 90))
        result = apply_plan(self.folder, plan, now=WHEN)
        after = files_of(self.folder)
        self.assertEqual(result["files"], ["Map001.json"])
        self.assertEqual({k for k in after if after[k] != self.before[k]}, {"Map001.json"})
        self.assertEqual(len(after["Map001.json"]), len(self.before["Map001.json"]))      # "24" -> "90": same width
        self.assertEqual(after["Map001.json"], self.before["Map001.json"].replace(b"[24,24,0]", b"[90,90,0]"))
        backup = backups_folder(self.folder) / result["operation"]
        self.assertEqual((backup / "Map001.json").read_bytes(), self.before["Map001.json"])
        self.assertEqual(sorted(p.name for p in backup.iterdir()), ["Map001.json", "manifest.json"])
        manifest = json.loads((backup / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["status"], manifest["pairs"], manifest["schema_version"]),
                         (APPLIED, [["switch", 24, 90]], 1))
        self.assertTrue(result["operation"].startswith("20261201-093000-"))

    def test_the_project_rescans_clean_afterwards(self):
        apply_plan(self.folder, plan_for(self.folder, (S, 24, 90), (V, 4, 91)), now=WHEN)
        again = plan_for(self.folder, (S, 90, 24), (V, 91, 4))
        self.assertTrue(again.ok)
        self.assertEqual(plan_for(self.folder, (S, 24, 200)).changes, ())     # nothing uses 24 any more

    def test_a_swap_is_applied_and_checked(self):
        data = self.data()
        data["Map001.json"]["events"][1]["pages"][1]["list"].insert(0, command(121, [47, 47, 1]))
        write_project(self.folder, data)
        apply_plan(self.folder, plan_for(self.folder, (S, 24, 47), (S, 47, 24)), now=WHEN)
        text = (self.folder / "Map001.json").read_bytes()
        self.assertIn(b'"parameters":[47,47,0]', text)
        self.assertIn(b'"parameters":[24,24,1]', text)

    def test_the_editor_copies_of_route_steps_change_too(self):
        data = self.data()
        steps = data["Map001.json"]["events"][1]["pages"][0]["list"][2]["parameters"][1]["list"]
        steps.insert(0, route_step(27, [70]))
        data["Map001.json"]["events"][1]["pages"][0]["list"].insert(3, command(505, [route_step(27, [70])], 1))
        write_project(self.folder, data)
        apply_plan(self.folder, plan_for(self.folder, (S, 70, 71)), now=WHEN)
        parsed = json.loads((self.folder / "Map001.json").read_text(encoding="utf-8"))
        page = parsed["events"][1]["pages"][0]
        self.assertEqual(page["list"][2]["parameters"][1]["list"][0]["parameters"], [71])
        self.assertEqual(page["list"][3]["parameters"][0]["parameters"], [71])

    def test_unnamed_files_are_never_touched(self):
        apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN)
        after = files_of(self.folder)
        for name in ("CommonEvents.json", "Troops.json", "System.json"):
            self.assertEqual(after[name], self.before[name])


class ProgressTests(Base):
    def test_the_steps_are_told_in_order_and_change_nothing_about_the_result(self):
        steps = []
        said = lambda text, done=None, total=None: steps.append((text, done, total))   # noqa: E731
        plain_folder = write_project(self.root / "other" / "data", self.data())
        plain = apply_plan(plain_folder, plan_for(plain_folder, (S, 24, 90)), now=WHEN)
        told = apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN, progress=said)
        self.assertEqual({k: v for k, v in told.items() if k not in ("folder", "operation")},
                         {k: v for k, v in plain.items() if k not in ("folder", "operation")})
        texts = [t for t, _, _ in steps]
        order = ["Checking that no file changed since the preview", "Preparing the new files",
                 "Saving a backup of the original files", "Writing Map001.json", "Checking the result"]
        self.assertEqual([t for t in texts if t in order], order)
        self.assertIn(("Writing Map001.json", 1, 1), steps)
        self.assertTrue(any(t.startswith("Checking the result: searching for switch 90") for t in texts))
        self.assertEqual(files_of(self.folder), files_of(plain_folder))

    def test_a_callback_that_fails_changes_nothing(self):
        def broken(*args):
            raise RuntimeError("the screen is gone")
        other = write_project(self.root / "other" / "data", self.data())
        apply_plan(other, plan_for(other, (S, 24, 90)), now=WHEN)
        result = apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN, progress=broken)
        self.assertEqual(files_of(self.folder), files_of(other))
        self.assertEqual(list_operations(self.folder)[0]["status"], APPLIED)
        undo_operation(self.folder, progress=broken)
        self.nothing_changed()
        self.assertEqual(result["files"], ["Map001.json"])

    def test_a_refused_apply_tells_nothing_about_writing(self):
        steps = []
        plan = plan_for(self.folder, (S, 24, 90))
        path = self.folder / "Map001.json"
        path.write_bytes(path.read_bytes() + b" ")
        with self.assertRaises(ApplyError):
            apply_plan(self.folder, plan, now=WHEN, progress=lambda *a: steps.append(a[0]))
        self.assertFalse([t for t in steps if t.startswith("Writing")])

    def test_undo_names_each_file(self):
        apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN)
        steps = []
        undo_operation(self.folder, progress=lambda *a: steps.append(a))
        self.assertIn(("Checking Map001.json against its backup", 1, 1), steps)
        self.assertIn(("Putting back Map001.json", 1, 1), steps)


class RefusalTests(Base):
    def test_a_plan_that_cannot_be_applied_writes_nothing(self):
        plan = plan_for(self.folder, (S, 24, 28))                     # 28 is used
        with self.assertRaisesRegex(ApplyError, "cannot be applied"):
            apply_plan(self.folder, plan)
        self.nothing_changed()
        self.assertFalse(backups_folder(self.folder).exists())

    def test_nothing_to_change_is_said(self):
        with self.assertRaisesRegex(ApplyError, "nothing to change"):
            apply_plan(self.folder, plan_for(self.folder, (S, 77, 78)))

    def test_a_file_changed_after_the_plan_stops_everything(self):
        plan = plan_for(self.folder, (S, 24, 90))
        (self.folder / "Troops.json").write_bytes(self.before["Troops.json"] + b" ")     # the editor saved
        with self.assertRaisesRegex(ApplyError, "Troops.json changed after the plan was made"):
            apply_plan(self.folder, plan)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])
        self.assertFalse(backups_folder(self.folder).exists())

    def test_system_json_is_part_of_the_signatures(self):
        plan = plan_for(self.folder, (S, 24, 90))
        (self.folder / "System.json").write_bytes(b'{"switches":[null,"a"]}')
        with self.assertRaisesRegex(ApplyError, "System.json changed"):
            apply_plan(self.folder, plan)

    def test_a_new_map_appearing_stops_it(self):
        plan = plan_for(self.folder, (S, 24, 90))
        (self.folder / "Map002.json").write_bytes(b'{"events":[]}')
        with self.assertRaisesRegex(ApplyError, "Map002.json appeared"):
            apply_plan(self.folder, plan)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])

    def test_a_deleted_file_stops_it(self):
        plan = plan_for(self.folder, (S, 24, 90))
        (self.folder / "Troops.json").unlink()
        with self.assertRaisesRegex(ApplyError, "cannot be read now"):
            apply_plan(self.folder, plan)

    def test_a_plan_without_signatures_cannot_be_checked(self):
        snap = read_snapshot(self.folder)
        with self.assertRaisesRegex(ApplyError, "cannot be checked"):
            apply_plan(self.folder, make_plan(snap.walk, [(S, 24, 90)]))

    def test_confirmation_is_needed_for_unedited_uses_and_for_an_incomplete_search(self):
        data = self.data()
        data["Map001.json"]["events"][1]["pages"][1]["list"].insert(0, command(355, ["$gameSwitches.value(24)"]))
        write_project(self.folder, data)
        before = files_of(self.folder)
        plan = plan_for(self.folder, (S, 24, 90))
        with self.assertRaisesRegex(ApplyError, "needs your confirmation"):
            apply_plan(self.folder, plan)
        self.assertEqual(files_of(self.folder), before)
        apply_plan(self.folder, plan, confirm=True, now=WHEN)
        self.assertIn(b"$gameSwitches.value(24)", (self.folder / "Map001.json").read_bytes())    # left alone

    def test_an_unreadable_backup_location_stops_before_any_write(self):
        (self.folder / ".story-adjuster").write_bytes(b"in the way")     # a file where the folder should be
        with self.assertRaisesRegex(ApplyError, "(?s)backup could not be made.*nothing was changed"):
            apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)))
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])


class RollbackTests(Base):
    def two_files(self):
        data = self.data()
        data["CommonEvents.json"][1]["list"].insert(0, command(121, [24, 24, 0]))
        write_project(self.folder, data)
        self.before = files_of(self.folder)
        return plan_for(self.folder, (S, 24, 90))

    def test_a_write_that_fails_halfway_puts_every_file_back(self):
        plan = self.two_files()
        calls = []

        def failing(path, data):
            calls.append(path.name)
            if len(calls) == 2:
                raise WriteError("Map001.json could not be written (disk full).")
            write_atomic(path, data)

        with self.assertRaisesRegex(ApplyError, "(?s)disk full.*put back as they were"):
            apply_plan(self.folder, plan, now=WHEN, writer=failing)
        for name in ("CommonEvents.json", "Map001.json"):
            self.assertEqual((self.folder / name).read_bytes(), self.before[name], name)
        (op,) = list_operations(self.folder)
        self.assertEqual(op["status"], ROLLED_BACK)

    def test_a_half_written_file_is_restored_too(self):
        plan = self.two_files()

        def corrupting(path, data):
            path.write_bytes(data[: len(data) // 2])                  # a torn write, then the failure
            raise WriteError("torn write")

        with self.assertRaisesRegex(ApplyError, "torn write"):
            apply_plan(self.folder, plan, now=WHEN, writer=corrupting)
        for name in ("CommonEvents.json", "Map001.json"):
            self.assertEqual((self.folder / name).read_bytes(), self.before[name], name)

    def test_a_failed_check_after_writing_rolls_back_loudly(self):
        plan = plan_for(self.folder, (S, 24, 90))

        def sneaky(path, data):
            write_atomic(path, data.replace(b"Innkeeper", b"Innkeeper2"))      # a change nobody planned

        with self.assertRaisesRegex(ApplyError, "(?s)check after writing failed.*Map001.json.*put back"):
            apply_plan(self.folder, plan, now=WHEN, writer=sneaky)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])

    def test_a_check_that_finds_the_wrong_numbers_rolls_back(self):
        plan = plan_for(self.folder, (S, 24, 90))

        def wrong(path, data):
            write_atomic(path, data.replace(b"[90,90,0]", b"[91,91,0]"))      # same size, wrong number

        # the patcher proved the planned bytes, so only the rescan can see this
        with self.assertRaises(ApplyError) as caught:
            apply_plan(self.folder, plan, now=WHEN, writer=wrong)
        self.assertIn("put back", str(caught.exception))
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])


class CountCheckTests(Base):
    def test_a_plan_that_misses_a_use_is_caught_by_the_rescan_and_rolled_back(self):
        import dataclasses
        plan = plan_for(self.folder, (S, 24, 90))
        self.assertGreater(len(plan.changes), 2)
        partial = dataclasses.replace(plan, changes=tuple(c for c in plan.changes if "Innkeeper" in c.label))
        with self.assertRaisesRegex(ApplyError, "(?s)switch 24 has 2 uses.*expected 0.*put back"):
            apply_plan(self.folder, partial, now=WHEN)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])
        self.assertEqual(list_operations(self.folder)[0]["status"], ROLLED_BACK)


class UndoTests(Base):
    def applied(self):
        return apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN)

    def test_undo_puts_back_the_exact_bytes(self):
        result = self.applied()
        done = undo_operation(self.folder)
        self.assertEqual(files_of(self.folder).get("Map001.json"), self.before["Map001.json"])
        self.assertEqual((done["operation"], done["restored"]), (result["operation"], ["Map001.json"]))
        self.assertEqual(list_operations(self.folder)[0]["status"], UNDONE)

    def test_undo_twice_says_there_is_nothing_to_undo(self):
        self.applied()
        undo_operation(self.folder)
        with self.assertRaisesRegex(ApplyError, "nothing to undo"):
            undo_operation(self.folder)

    def test_a_later_change_to_the_file_blocks_the_undo(self):
        self.applied()
        path = self.folder / "Map001.json"
        edited = path.read_bytes().replace(b"Innkeeper", b"Barkeeper")        # the person kept working
        path.write_bytes(edited)
        with self.assertRaisesRegex(ApplyError, "changed after the operation"):
            undo_operation(self.folder)
        self.assertEqual(path.read_bytes(), edited)

    def test_a_damaged_backup_is_refused_not_restored(self):
        result = self.applied()
        (result["folder"] / "Map001.json").write_bytes(b"{}")
        with self.assertRaisesRegex(ApplyError, "damaged"):
            undo_operation(self.folder)

    def test_an_interrupted_apply_can_be_undone(self):
        result = self.applied()
        manifest_path = result["folder"] / "manifest.json"
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest["status"] = "applying"                                       # the run died before saying "applied"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        undo_operation(self.folder)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])

    def test_a_file_that_is_already_as_before_is_skipped(self):
        result = self.applied()
        write_atomic(self.folder / "Map001.json", self.before["Map001.json"])
        done = undo_operation(self.folder)
        self.assertEqual(done["restored"], [])
        self.assertTrue(result["folder"].exists())

    def test_the_latest_operation_is_undone_first_and_one_can_be_named(self):
        first = self.applied()
        second = apply_plan(self.folder, plan_for(self.folder, (S, 90, 91)),
                            now=datetime(2026, 12, 1, 10, 0, 0))
        self.assertEqual(undo_operation(self.folder)["operation"], second["operation"])
        self.assertEqual(undo_operation(self.folder, first["operation"])["operation"], first["operation"])
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])

    def test_naming_an_operation_that_is_not_there_or_not_applied(self):
        with self.assertRaisesRegex(ApplyError, "no operation 'x'"):
            undo_operation(self.folder, "x")
        with self.assertRaisesRegex(ApplyError, "nothing to undo"):
            undo_operation(self.folder)

    def test_a_manifest_from_a_newer_version_or_a_foreign_one_is_refused(self):
        result = self.applied()
        path = result["folder"] / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(dict(manifest, min_reader_version=99)), encoding="utf-8")
        with self.assertRaisesRegex(ApplyError, "newer version"):
            undo_operation(self.folder)
        path.write_text(json.dumps(dict(manifest, file_type="something-else")), encoding="utf-8")
        with self.assertRaisesRegex(ApplyError, "not an operation made by this tool"):
            undo_operation(self.folder)
        path.write_text("{broken", encoding="utf-8")
        with self.assertRaisesRegex(ApplyError, "not valid JSON"):
            undo_operation(self.folder)

    def test_unknown_manifest_fields_survive_the_update(self):
        result = self.applied()
        path = result["folder"] / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        path.write_text(json.dumps(dict(manifest, from_the_future={"x": 1})), encoding="utf-8")
        undo_operation(self.folder)
        kept = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual((kept["from_the_future"], kept["status"]), ({"x": 1}, UNDONE))

    def test_no_backups_at_all(self):
        with self.assertRaisesRegex(ApplyError, "nothing to undo"):
            undo_operation(self.folder)

    def test_the_backup_folder_is_not_read_as_game_data(self):
        self.applied()
        snap = read_snapshot(self.folder)
        self.assertEqual(sorted(snap.signatures), ["CommonEvents.json", "Map001.json", "System.json", "Troops.json"])


class LockTests(Base):
    def test_a_leftover_lock_stops_apply_and_undo_and_changes_nothing(self):
        plan = plan_for(self.folder, (S, 24, 90))
        lock = self.folder / ".story-adjuster" / "lock"
        lock.parent.mkdir()
        lock.write_text("pid 1\n", encoding="utf-8")
        with self.assertRaisesRegex(ApplyError, "Another apply or undo is running"):
            apply_plan(self.folder, plan)
        self.nothing_changed()
        self.assertTrue(lock.exists())                                 # not ours to remove
        lock.unlink()
        apply_plan(self.folder, plan, now=WHEN)
        applied = files_of(self.folder)
        lock.write_text("pid 1\n", encoding="utf-8")
        with self.assertRaisesRegex(ApplyError, "Another apply or undo is running"):
            undo_operation(self.folder)
        self.assertEqual(files_of(self.folder), applied)
        self.assertTrue(lock.exists())

    def test_the_lock_is_removed_after_success_and_after_failure(self):
        lock = self.folder / ".story-adjuster" / "lock"
        apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN)
        self.assertFalse(lock.exists())
        undo_operation(self.folder)
        self.assertFalse(lock.exists())
        with self.assertRaises(ApplyError):
            apply_plan(self.folder, plan_for(self.folder, (S, 24, 28)))
        self.assertFalse(lock.exists())

        def failing(path, data):
            raise WriteError("no")
        with self.assertRaises(ApplyError):
            apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN, writer=failing)
        self.assertFalse(lock.exists())

    def test_a_second_apply_started_during_the_first_is_refused_and_loses_nothing(self):
        plan_a = plan_for(self.folder, (S, 24, 90))
        plan_b = plan_for(self.folder, (S, 24, 91))                    # built from the same original bytes
        outcome = []

        def writer(path, data):
            try:
                apply_plan(self.folder, plan_b, now=WHEN)
            except ApplyError as e:
                outcome.append(str(e))
            write_atomic(path, data)

        apply_plan(self.folder, plan_a, now=WHEN, writer=writer)
        self.assertEqual(len(outcome), 1)
        self.assertIn("Another apply or undo is running", outcome[0])
        self.assertIn(b"[90,90,0]", (self.folder / "Map001.json").read_bytes())
        self.assertEqual(len(list_operations(self.folder)), 1)

    def test_a_file_saved_by_someone_else_between_two_writes_is_caught_before_it_is_overwritten(self):
        data = self.data()
        data["CommonEvents.json"][1]["list"].insert(0, command(121, [24, 24, 0]))
        write_project(self.folder, data)
        before = files_of(self.folder)
        plan = plan_for(self.folder, (S, 24, 90))
        editor_copy = before["Map001.json"].replace(b"Innkeeper", b"Barkeeper")
        calls = []

        def writer(path, content):
            calls.append(path.name)
            write_atomic(path, content)
            if len(calls) == 1:                                        # the editor saves the other file now
                (self.folder / "Map001.json").write_bytes(editor_copy)

        with self.assertRaisesRegex(ApplyError, "changed while the change was being applied"):
            apply_plan(self.folder, plan, now=WHEN, writer=writer)
        self.assertEqual(calls, ["CommonEvents.json"])                 # the second file was never overwritten
        self.assertEqual((self.folder / "CommonEvents.json").read_bytes(), before["CommonEvents.json"])
        self.assertEqual((self.folder / "Map001.json").read_bytes(), editor_copy)   # and the editor's save survives


class FailedRollbackTests(Base):
    def test_a_rollback_that_fails_stays_eligible_for_undo(self):
        from unittest import mock
        plan = plan_for(self.folder, (S, 24, 90))
        real = write_atomic

        def failing_in_data(path, data):
            if Path(path).parent == self.folder:                       # the game files fail, the backup works
                Path(path).write_bytes(data[: len(data) // 2])         # torn, and then it cannot be repaired
                raise WriteError("locked")
            real(path, data)

        with mock.patch("rpg_story_adjuster.apply.write_atomic", failing_in_data):
            with self.assertRaisesRegex(ApplyError, "(?s)locked.*could NOT be put back.*run undo"):
                apply_plan(self.folder, plan, now=WHEN, writer=failing_in_data)
        (op,) = list_operations(self.folder)
        self.assertEqual((op["status"], op["failed_files"]), ("rollback-failed", ["Map001.json"]))
        self.assertNotEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])
        done = undo_operation(self.folder)                              # the lock is gone: finish the job
        self.assertEqual(done["restored"], ["Map001.json"])
        self.assertEqual((self.folder / "Map001.json").read_bytes(), self.before["Map001.json"])
        self.assertEqual(list_operations(self.folder)[0]["status"], UNDONE)


    def failing_rollback(self):
        from unittest import mock
        plan = plan_for(self.folder, (S, 24, 90))
        real = write_atomic

        def failing_in_data(path, data):
            if Path(path).parent == self.folder:
                Path(path).write_bytes(data[: len(data) // 2])
                raise WriteError("locked")
            real(path, data)

        with mock.patch("rpg_story_adjuster.apply.write_atomic", failing_in_data):
            with self.assertRaises(ApplyError):
                apply_plan(self.folder, plan, now=WHEN, writer=failing_in_data)

    def test_the_checksum_left_by_the_failed_rollback_is_recorded(self):
        self.failing_rollback()
        (op,) = list_operations(self.folder)
        torn = (self.folder / "Map001.json").read_bytes()
        self.assertEqual(op["residual"], {"Map001.json": hashlib.sha256(torn).hexdigest()})

    def test_an_edit_made_after_a_failed_rollback_is_not_erased_by_undo(self):
        self.failing_rollback()
        edited = b"the user's own work"
        (self.folder / "Map001.json").write_bytes(edited)
        with self.assertRaisesRegex(ApplyError, "unknown state|changed after"):
            undo_operation(self.folder)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), edited)
        self.assertEqual(list_operations(self.folder)[0]["status"], "rollback-failed")


    def test_undo_after_a_failed_rollback_leaves_files_the_run_never_wrote_alone(self):
        data = self.data()
        data["CommonEvents.json"][1]["list"].insert(0, command(121, [24, 24, 0]))
        write_project(self.folder, data)
        before = files_of(self.folder)
        plan = plan_for(self.folder, (S, 24, 90))
        editor_copy = before["Map001.json"].replace(b"Innkeeper", b"Barkeeper")
        calls = []

        def writer(path, content):
            calls.append(path.name)
            write_atomic(path, content)
            if len(calls) == 1:
                (self.folder / "Map001.json").write_bytes(editor_copy)    # saved by the editor, never ours

        from unittest import mock
        real = write_atomic

        def breaking_restore(path, content):
            if Path(path) == self.folder / "CommonEvents.json" and content == before["CommonEvents.json"]:
                raise WriteError("locked")
            real(path, content)

        with mock.patch("rpg_story_adjuster.apply.write_atomic", breaking_restore):
            with self.assertRaisesRegex(ApplyError, "could NOT be put back"):
                apply_plan(self.folder, plan, now=WHEN, writer=writer)
        done = undo_operation(self.folder)
        self.assertEqual(done["restored"], ["CommonEvents.json"])
        self.assertEqual((self.folder / "CommonEvents.json").read_bytes(), before["CommonEvents.json"])
        self.assertEqual((self.folder / "Map001.json").read_bytes(), editor_copy)

    def test_when_the_note_for_undo_cannot_be_saved_the_message_says_so(self):
        from unittest import mock
        plan = plan_for(self.folder, (S, 24, 90))
        real = write_atomic

        def failing(path, data):
            if Path(path).parent == self.folder:
                Path(path).write_bytes(data[: len(data) // 2])
                raise WriteError("locked")
            real(path, data)

        with mock.patch("rpg_story_adjuster.apply.write_atomic", failing), \
                mock.patch("rpg_story_adjuster.apply._update_manifest", return_value=False):
            with self.assertRaisesRegex(ApplyError, "could not be saved either.*Copy only the files named above \\(Map001.json\\).*Do not copy the other"):
                apply_plan(self.folder, plan, now=WHEN, writer=failing)


class LockWriteTests(Base):
    def test_a_lock_that_cannot_be_written_is_a_plain_refusal_and_leaves_nothing_behind(self):
        from unittest import mock
        plan = plan_for(self.folder, (S, 24, 90))
        with mock.patch("rpg_story_adjuster.apply.os.fdopen", side_effect=OSError(28, "No space left on device")):
            with self.assertRaisesRegex(ApplyError, "lock file could not be written"):
                apply_plan(self.folder, plan)
        self.assertFalse((self.folder / ".story-adjuster" / "lock").exists())
        self.nothing_changed()

    def test_the_descriptor_is_closed_when_no_file_object_took_it_over(self):
        from unittest import mock
        plan = plan_for(self.folder, (S, 24, 90))
        closed = []
        real_close = os.close
        with mock.patch("rpg_story_adjuster.apply.os.fdopen", side_effect=OSError(28, "full")), \
                mock.patch("rpg_story_adjuster.apply.os.close", side_effect=lambda fd: (closed.append(fd), real_close(fd))):
            with self.assertRaises(ApplyError):
                apply_plan(self.folder, plan)
        self.assertEqual(len(closed), 1)                      # on Windows an open lock cannot be deleted


class InventoryTests(Base):
    def test_an_unreadable_file_can_be_confirmed_and_a_later_change_to_it_is_caught(self):
        (self.folder / "Map002.json").write_bytes(b"{not json")
        plan = plan_for(self.folder, (S, 24, 90))
        self.assertTrue(plan.needs_confirmation)
        with self.assertRaisesRegex(ApplyError, "needs your confirmation"):
            apply_plan(self.folder, plan)
        (self.folder / "Map002.json").write_bytes(b"{not json, but different")
        with self.assertRaisesRegex(ApplyError, "Map002.json changed after the plan"):
            apply_plan(self.folder, plan, confirm=True)
        plan = plan_for(self.folder, (S, 24, 90))
        apply_plan(self.folder, plan, confirm=True, now=WHEN)          # not "appeared": it was known
        self.assertEqual((self.folder / "Map002.json").read_bytes(), b"{not json, but different")

    def test_a_file_that_cannot_be_opened_is_not_new_either(self):
        from rpg_story_adjuster.model import Problem
        import dataclasses
        plan = plan_for(self.folder, (S, 24, 90))
        (self.folder / "Map003.json").write_bytes(b"{}")
        coverage = dataclasses.replace(plan.coverage, problems=(Problem("Map003.json", (), "could not be opened"),))
        apply_plan(self.folder, dataclasses.replace(plan, coverage=coverage), confirm=True, now=WHEN)


class OrderTests(Base):
    def test_the_order_does_not_depend_on_the_random_part_of_the_name(self):
        from unittest import mock
        with mock.patch("rpg_story_adjuster.apply.secrets.token_hex", side_effect=["ffff", "0000"]):
            first = apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN)
            second = apply_plan(self.folder, plan_for(self.folder, (S, 90, 91)), now=WHEN)
        self.assertGreater(first["operation"], second["operation"])     # names sort the wrong way round
        self.assertEqual([o["operation"] for o in list_operations(self.folder)],
                         [first["operation"], second["operation"]])
        self.assertEqual(undo_operation(self.folder)["operation"], second["operation"])


class ManifestFieldTests(Base):
    def broken(self, **changes):
        result = apply_plan(self.folder, plan_for(self.folder, (S, 24, 90)), now=WHEN)
        path = result["folder"] / "manifest.json"
        manifest = json.loads(path.read_text(encoding="utf-8"))
        for key, value in changes.items():
            if value is KeyError:
                del manifest[key]
            else:
                manifest[key] = value
        path.write_text(json.dumps(manifest), encoding="utf-8")

    def test_malformed_manifests_are_plain_refusals_not_tracebacks(self):
        for changes in ({"files": []}, {"files": KeyError}, {"operation": KeyError}, {"operation": 5},
                        {"status": "weird"}, {"status": KeyError}, {"files": {"Map001.json": {"before": 1}}},
                        {"files": {"../outside.json": {"before": "a", "after": "b"}}},
                        {"files": {"sub/Map001.json": {"before": "a", "after": "b"}}},
                        {"failed_files": "Map001.json"}):
            with self.subTest(changes=changes):
                self.setUp()
                self.broken(**changes)
                with self.assertRaisesRegex(ApplyError, "manifest is damaged|not valid"):
                    undo_operation(self.folder)
                with self.assertRaisesRegex(ApplyError, "manifest is damaged|not valid"):
                    undo_operation(self.folder, "anything")


class OtherKindsOfOperationTests(Base):
    """The steps of an apply are the same for every kind of operation (a `_Job`); this uses a made-up kind to
    show that backup, manifest, rollback and undo do not depend on switch and variable numbers."""

    def job(self, verify=None, known=None):
        sigs = read_snapshot(self.folder).signatures

        def patch(originals):
            return {"Map001.json": originals["Map001.json"] + b" "}
        return apply_module._Job(signatures={"Map001.json": sigs["Map001.json"]}, patch=patch,
                                 verify=verify or (lambda data, originals, changed: None),
                                 fields={"kind": "made-up", "things": 3}, known=known,
                                 nothing="no change", result={"things": 3})

    def run_job(self, job):
        with apply_module._locked(self.folder):
            return apply_module._run(self.folder, job, WHEN, write_atomic)

    def test_it_backs_up_records_its_own_fields_and_can_be_undone(self):
        result = self.run_job(self.job())
        self.assertEqual((result["files"], result["things"]), (["Map001.json"], 3))
        manifest = json.loads((result["folder"] / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((manifest["kind"], manifest["things"], manifest["status"]), ("made-up", 3, APPLIED))
        self.assertEqual((result["folder"] / "Map001.json").read_bytes(), self.before["Map001.json"])
        undo_operation(self.folder)
        self.assertEqual(files_of(self.folder), self.before)

    def test_a_failed_check_after_writing_puts_everything_back(self):
        def verify(data, originals, changed):
            raise ApplyError("the check said no")
        with self.assertRaises(ApplyError) as caught:
            self.run_job(self.job(verify=verify))
        self.assertIn("Your files were put back as they were.", str(caught.exception))
        self.assertEqual(files_of(self.folder), self.before)

    def test_nothing_to_change_says_the_kinds_own_sentence(self):
        job = self.job()
        job = apply_module._Job(job.signatures, lambda originals: {}, job.verify, job.fields, None, "no change")
        with self.assertRaises(ApplyError) as caught:
            self.run_job(job)
        self.assertEqual(str(caught.exception), "no change")

    def test_a_file_that_appears_matters_only_when_the_kind_asks_for_it(self):
        (self.folder / "Map099.json").write_bytes(b'{"events": []}')
        self.run_job(self.job(known=None))                         # not watched: applies
        undo_operation(self.folder)
        with self.assertRaises(ApplyError) as caught:
            self.run_job(self.job(known=frozenset({"Map001.json"})))
        self.assertIn("Map099.json", str(caught.exception))
        self.assertIn("appeared after the plan was made", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
