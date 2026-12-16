"""Apply a plan to a game's data folder, and undo it. The only module that writes to a game project.

The order is fixed, and each step is a promise. The steps are the same for every kind of operation; what is
specific to one kind (which files, how to patch them, how to check the result) is a `_Job`, and `_run` carries
it out. There are two kinds: renumbering switches and variables (`apply_plan`) and carrying edited text back into
command lists (`apply_text_plan`, checked afterwards by `textverify.py`).

  1. Refuse a plan that cannot be applied, has nothing to change, or needs confirmation that was not given.
  2. Signature check: every file the plan was built from must still have the same checksum. A file the editor
     (or anything else) changed since the plan was made stops everything, before a byte is written.
  3. Patch in memory (`patch.patch_ints`, which proves that only the listed numbers differ) for every file.
  4. Back up the original bytes of the files that will change, inside the data folder
     (`.story-adjuster/backups/<operation>/`), with a manifest, and read the backup back to check it.
  5. Write each file through the safe writer. If any write fails, every file already written is restored
     from the backup, and the person is told.
  6. Rescan and check the result against the plan: files the plan did not name have the checksum they had; the
     changed files have the expected checksum; every old number has lost its uses and every new number holds
     exactly the uses that moved to it; the uses the plan could not edit are unchanged; no new read problem.
     If the check fails, everything is restored from the backup and the failure is reported loudly.
  7. The manifest says "applied". It is the Undo entry.

Apply and undo take a lock file (`.story-adjuster/lock`, created exclusively) for the whole operation, so two
runs of this tool on one project cannot interleave. The lock cannot stop another program (the editor): for
that, the signature is checked once more right before each file is written.

`undo_operation` restores the files of an applied operation from its backup, but only when each file is still
exactly as the operation left it (or as it was before, after an interrupted run); otherwise it refuses, because
restoring would erase changes made since.

The manifest is a data format (CONVENTIONS section 3): it has a file type, a schema version and the oldest
reader version that can use it, a newer file is refused with a plain message, and unknown fields are kept
when the manifest is updated.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import secrets
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable

from rpg_story_adjuster import __version__
from rpg_story_adjuster.jsonio import WriteError, write_atomic
from rpg_story_adjuster import textverify
from rpg_story_adjuster.patch import IntPatch, PatchError, patch_ints, patch_lists
from rpg_story_adjuster.plan import Plan
from rpg_story_adjuster.project import ProjectError, data_folder, event_file_names, read_snapshot, report
from rpg_story_adjuster.scan import scan
from rpg_story_adjuster.speed import without_gc
from rpg_story_adjuster.textplan import TextPlan

BACKUP_DIR = (".story-adjuster", "backups")
MANIFEST = "manifest.json"
FILE_TYPE = "rpg-story-adjuster-operation"
SCHEMA_VERSION = 2                       # the newest manifest this version can read and write
# Version history of the manifest: 1 = renumbering operations. 2 = adds the `kind` field and text operations.
# A manifest says in `min_reader_version` which reader it needs: renumbering operations still say 1 (an older tool
# can undo them), text operations say 2 (an older tool refuses them with "update the tool").

LOCK = "lock"
APPLYING, APPLIED, ROLLED_BACK, UNDONE = "applying", "applied", "rolled-back", "undone"
ROLLBACK_FAILED = "rollback-failed"       # some files could not be put back: undo can still finish the job
_STATUSES = (APPLYING, APPLIED, ROLLED_BACK, UNDONE, ROLLBACK_FAILED)
UNDOABLE = (APPLIED, APPLYING, ROLLBACK_FAILED)


class ApplyError(Exception):
    """Nothing (more) was changed, or what was changed was put back. The text is meant for the user."""


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def backups_folder(data: Path) -> Path:
    return Path(data).joinpath(*BACKUP_DIR)


@contextlib.contextmanager
def _locked(data: Path):
    """One apply or undo at a time per project. The lock is a file created exclusively and removed at the end."""
    lock = Path(data).joinpath(BACKUP_DIR[0], LOCK)
    try:
        lock.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise ApplyError(f"The backup could not be made ({e.strerror or e}), so nothing was changed. Check that "
                         "the project folder is writable and has free space.") from None
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise ApplyError(f"Another apply or undo is running on this project, or one stopped without finishing "
                         f"(the file {lock} is left over). If you are sure nothing is running, delete that file "
                         "and run the command again. Nothing was changed.") from None
    except OSError as e:
        raise ApplyError(f"The backup could not be made ({e.strerror or e}), so nothing was changed. Check that "
                         "the project folder is writable and has free space.") from None
    try:
        try:
            f = os.fdopen(fd, "w", encoding="utf-8")
        except OSError:
            os.close(fd)                                    # no file object owns it yet: close it ourselves
            raise
        with f:                                             # from here the file object closes it, also on errors
            f.write(f"pid {os.getpid()} since {datetime.now().isoformat(timespec='seconds')}\n")
    except OSError as e:
        try:
            lock.unlink()
        except OSError:
            pass
        raise ApplyError(f"The lock file could not be written ({e.strerror or e}), so nothing was changed. "
                         f"Check free space and that the project folder is writable; if {lock} is still there, "
                         "delete it.") from None
    try:
        yield
    finally:
        try:
            lock.unlink()
        except OSError:
            pass


# --------------------------------------------------------------------------------------------
# apply
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class _Job:
    """What is specific to one kind of operation. Everything else in an apply (the signature check, the backup,
    the writes, the rollback, the manifest, the lock) is the same promise for every kind, in `_run`."""
    signatures: dict            # file -> sha256 the operation was made from: every one must still match
    patch: Callable             # (originals) -> {name: new bytes}, only the files that really change
    verify: Callable            # (data, originals, changed) -> None; raises ApplyError at the first difference
    fields: dict                # what the manifest records about this kind of operation
    known: frozenset | None = None      # files that are not "new"; None: a file that appears does not matter
    nothing: str = "The files already hold the new numbers, so there is nothing to write."
    kind: str = "renumber"      # recorded in the manifest
    schema: int = 1             # the manifest version this kind of operation needs a reader to know
    result: dict = field(default_factory=dict)      # added to what the run returns


def _say(progress: Callable | None, text: str, done: int | None = None, total: int | None = None) -> None:
    """Tell the caller what is happening (`progress(text, done, total)`); done/total count files when they are known.
    Best effort (see `project.report`): what the callback does, or fails to do, never changes the result."""
    report(progress, text, done, total)


def apply_plan(project: Path, plan: Plan, *, confirm: bool = False, now: datetime | None = None,
               writer: Callable = write_atomic, previous: dict | None = None,
               progress: Callable | None = None) -> dict:
    """Apply `plan` to the project. Returns {"operation", "folder", "files", "numbers"} or raises ApplyError.
    `previous` is the `parts` of the snapshot the plan was made from: the check after writing then parses only
    the files whose bytes changed (every file is still hashed, so a file that changed unnoticed is still found).
    `progress(text, done, total)` is called as the steps go by (see `_say`)."""
    _refuse_unless_ready(plan, confirm)
    data = data_folder(Path(project))
    with _locked(data):
        return _run(data, _renumber_job(plan, previous, progress), now or datetime.now(), writer, progress)


def _renumber_job(plan: Plan, previous: dict | None = None, progress: Callable | None = None) -> _Job:
    return _Job(
        signatures=plan.signatures,
        patch=lambda originals: _patched_files(originals, plan),
        verify=lambda data, originals, changed: _verify(data, plan, originals, changed, previous, progress),
        fields={"pairs": [list(p) for p in plan.pairs], "numbers": len(plan.changes), "splits": len(plan.splits)},
        known=frozenset(plan.signatures) | {p.file for p in plan.coverage.problems},
        result={"numbers": len(plan.changes), "splits": len(plan.splits)})


class NothingToApply(ApplyError):
    """The text says what the project already has. Not a failure: nothing was written because nothing differs."""


def apply_text_plan(project: Path, plan: TextPlan, *, now: datetime | None = None,
                    writer: Callable = write_atomic, progress: Callable | None = None) -> dict:
    """Carry a text plan (`textplan.make_text_plan`) into the project. Returns {"operation", "folder", "files",
    "lists"} or raises ApplyError (`NothingToApply` when the text changes nothing). `progress(text, done, total)`
    is called as the steps go by (see `_say`)."""
    if not plan.ok:
        raise ApplyError("This text cannot be applied: " + " ".join(plan.refusals[:3]) +
                         (f" (and {len(plan.refusals) - 3} more)" if len(plan.refusals) > 3 else ""))
    if not plan.changes:
        raise NothingToApply("The text says what the project already has, so there is nothing to write.")
    data = data_folder(Path(project))
    with _locked(data):
        return _run(data, _text_job(data, plan, progress), now or datetime.now(), writer, progress)


def _text_job(data: Path, plan: TextPlan, progress: Callable | None = None) -> _Job:
    _say(progress, "Reading the project before anything is written")
    try:
        before = textverify.capture(data)           # under the lock, before the first write
    except textverify.CheckFailed as e:
        raise ApplyError(f"The project could not be read before anything was written ({e}). "
                         "Nothing was changed.") from None

    def patch(originals: dict) -> dict:
        changed = {}
        for name, patches in sorted(plan.patches.items()):
            try:
                new = patch_lists(originals[name], list(patches))
            except (PatchError, KeyError) as e:
                raise ApplyError(f"{name}: {e}") from None
            if new != originals[name]:
                changed[name] = new
        return changed

    def verify(data: Path, originals: dict, changed: dict) -> None:
        _say(progress, "Checking the result: reading the project again")
        try:
            textverify.verify_text_result(data, plan, before, changed)
        except textverify.CheckFailed as e:
            raise ApplyError(f"The check after writing failed: {e}.") from None

    per_file = Counter(c.file for c in plan.changes)
    return _Job(signatures=plan.signatures, patch=patch, verify=verify, kind="text", schema=2,
                fields={"lists": len(plan.changes), "lists_per_file": dict(sorted(per_file.items()))},
                nothing="The text says what the project already has, so there is nothing to write.",
                result={"lists": len(plan.changes)})


@without_gc
def _run(data: Path, job: _Job, when: datetime, writer: Callable, progress: Callable | None = None) -> dict:
    _say(progress, "Checking that no file changed since the preview")
    originals = _check_signatures(data, job)
    _say(progress, "Preparing the new files")
    changed = job.patch(originals)                            # {name: new bytes}, only files that really change
    if not changed:
        raise ApplyError(job.nothing)
    operation = when.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    folder = backups_folder(data) / operation
    manifest = {
        "file_type": FILE_TYPE, "schema_version": job.schema, "min_reader_version": job.schema, "kind": job.kind,
        "tool_version": __version__, "operation": operation, "created": when.isoformat(timespec="seconds"),
        "sequence": _next_sequence(data), "status": APPLYING, **job.fields,
        "files": {name: {"before": _sha(originals[name]), "after": _sha(new)} for name, new in changed.items()},
    }
    _say(progress, "Saving a backup of the original files", 0, len(changed))
    _write_backup(folder, changed, originals, manifest)
    attempted = []                                              # only files this run may have touched are restored
    try:
        for number, (name, new) in enumerate(changed.items(), 1):
            _say(progress, f"Writing {name}", number, len(changed))
            _still(data / name, manifest["files"][name]["before"])    # the editor may have saved since the check
            attempted.append(name)                                  # from here on a half-written file is ours
            writer(data / name, new)
        _say(progress, "Checking the result")
        job.verify(data, originals, changed)
    except (OSError, ApplyError, ProjectError) as e:
        _say(progress, "Something went wrong: putting the original files back")
        failed = _restore(data, folder, attempted, manifest)
        if failed:
            saved = _update_manifest(folder, status=ROLLBACK_FAILED, reason=str(e), failed_files=sorted(failed),
                                     residual={name: _residual(data / name) for name in sorted(failed)})
            if saved:
                how = ("Close the program that has them open and run undo to finish putting them back, or copy "
                       f"only these files from {folder} by hand (save a copy of any file you changed yourself first).")
            else:
                how = (f"The note that lets undo finish the job could not be saved either, so undo may refuse. "
                       f"Copy only the files named above ({', '.join(failed)}) from {folder} into the data "
                       "folder by hand. Do not copy the other backup files: they can be older than your "
                       "current copies. Save a copy of any file you changed yourself first.")
            raise ApplyError(f"{e}\nSome files could NOT be put back ({', '.join(failed)}). {how}") from None
        _update_manifest(folder, status=ROLLED_BACK, reason=str(e))
        raise ApplyError(f"{e}\nYour files were put back as they were.") from None
    _update_manifest(folder, status=APPLIED)
    return {"operation": operation, "folder": folder, "files": sorted(changed), **job.result}


def _residual(path: Path) -> str | None:
    """The checksum of what a failed rollback left in a file (None when it cannot even be read)."""
    try:
        return _sha(path.read_bytes())
    except OSError:
        return None


def _still(path: Path, sha: str) -> None:
    """Right before a write: the file must still be the one that was checked."""
    try:
        current = _sha(path.read_bytes())
    except OSError as e:
        raise ApplyError(f"{path.name} cannot be read just before it is written ({e.strerror or e}).") from None
    if current != sha:
        raise ApplyError(f"{path.name} changed while the change was being applied (the RPG Maker editor may have "
                         "saved it).")


def _next_sequence(data: Path) -> int:
    """The order of operations, kept in the manifests (not read from the clock): one more than the highest."""
    numbers = [m.get("sequence") for m in _manifests(data)]
    return 1 + max([n for n in numbers if type(n) is int] or [0])


def _refuse_unless_ready(plan: Plan, confirm: bool) -> None:
    if not plan.ok:
        raise ApplyError("This plan cannot be applied: " + " ".join(plan.conflicts or ["it has no numbers."]))
    if not plan.changes and not plan.splits:
        raise ApplyError("There is nothing to change: the old numbers are not used anywhere that was searched.")
    if not plan.signatures:
        raise ApplyError("This plan does not say which files it was built from, so it cannot be checked "
                         "against the project. Make the plan again.")
    if plan.needs_confirmation and not confirm:
        raise ApplyError("This plan leaves some uses of the old numbers where they are, or was built from an "
                         "incomplete search (see the preview). Applying it anyway needs your confirmation.")


def _check_signatures(data: Path, job: _Job) -> dict:
    """The bytes of every file the operation depends on, after checking each against its signature."""
    originals = {}
    names = set(job.signatures)
    for name in sorted(names):
        try:
            raw = (data / name).read_bytes()
        except OSError:
            raise ApplyError(f"{name} cannot be read now, but the plan was made from it. Make the plan again.") \
                from None
        if _sha(raw) != job.signatures[name]:
            raise ApplyError(f"{name} changed after the plan was made (the RPG Maker editor may have saved it). "
                             "Nothing was written. Close the editor and make the plan again.")
        originals[name] = raw
    if job.known is not None:
        appeared = sorted(set(event_file_names(data)) - job.known)      # a file that could not be read is not new
        if appeared:
            raise ApplyError(f"{', '.join(appeared)} appeared after the plan was made. Nothing was written. "
                             "Make the plan again.")
    return originals


def _patched_files(originals: dict, plan: Plan) -> dict:
    """The new bytes of every file the plan changes: first the command lists it replaces (ranges split, the number
    edits inside those lists already made), then the numbers everywhere else. Each step proves that nothing but
    what it was given changed."""
    per_file: dict = {}
    for c in plan.int_changes:
        per_file.setdefault(c.file, []).append(IntPatch(c.path, c.old, c.new))
    names = sorted(set(per_file) | set(plan.patches))
    changed = {}
    for name in names:
        if name not in originals:
            raise ApplyError(f"{name} is in the plan but not among the files it was built from. Make the plan again.")
        try:
            patched = patch_lists(originals[name], list(plan.patches.get(name, ())))
            patched = patch_ints(patched, per_file.get(name, []))
        except PatchError as e:
            raise ApplyError(f"{name}: {e}") from None
        if patched != originals[name]:
            changed[name] = patched
    return changed


def _write_backup(folder: Path, changed: dict, originals: dict, manifest: dict) -> None:
    """The original bytes of the files about to change, and the manifest, checked by reading them back."""
    try:
        folder.mkdir(parents=True, exist_ok=False)
        for name in changed:
            write_atomic(folder / name, originals[name])
        for name in changed:
            if _sha((folder / name).read_bytes()) != manifest["files"][name]["before"]:
                raise ApplyError(f"The backup of {name} does not match the original.")
        write_atomic(folder / MANIFEST, _manifest_bytes(manifest))
    except OSError as e:
        raise ApplyError(f"The backup could not be made ({getattr(e, 'strerror', None) or e}), so nothing was "
                         "changed. Check that the project folder is writable and has free space.") from None
    except ApplyError as e:
        raise ApplyError(f"{e} Nothing was changed.") from None


def _manifest_bytes(manifest: dict) -> bytes:
    return (json.dumps(manifest, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _update_manifest(folder: Path, **fields) -> bool:
    """Rewrite the manifest with some fields changed, keeping every other field (also unknown ones).
    Returns False when that was not possible (the backup files themselves are what matter)."""
    try:
        manifest = json.loads((folder / MANIFEST).read_bytes().decode("utf-8"))
        manifest.update(fields)
        write_atomic(folder / MANIFEST, _manifest_bytes(manifest))
    except (OSError, ValueError):
        return False
    return True


def _restore(data: Path, folder: Path, names: list, manifest: dict) -> list:
    """Put the original bytes back. Returns the names that could not be restored."""
    failed = []
    for name in sorted(set(names)):
        try:
            raw = (folder / name).read_bytes()
            if _sha(raw) != manifest["files"][name]["before"]:
                raise OSError("the backup copy is not the original")
            if (data / name).exists() and _sha((data / name).read_bytes()) == _sha(raw):
                continue
            write_atomic(data / name, raw)
        except OSError:
            failed.append(name)
    return failed


# --------------------------------------------------------------------------------------------
# the check after writing
# --------------------------------------------------------------------------------------------

def _verify(data: Path, plan: Plan, originals: dict, changed: dict, previous: dict | None = None,
            progress: Callable | None = None) -> None:
    """Rescan the written project and compare it with the plan. Raises ApplyError at the first difference.
    Files that still have the checksum they had in `previous` are not parsed again; every other file is."""
    _say(progress, "Checking the result: reading the project again")
    after = read_snapshot(data, previous, progress=progress)
    for name, old_sha in plan.signatures.items():
        expected = _sha(changed[name]) if name in changed else old_sha
        if after.signatures.get(name) != expected:
            what = "changed although the plan did not name it" if name not in changed else "is not what was written"
            raise ApplyError(f"The check after writing failed: {name} {what}.")
    if len(after.walk.problems) > len(plan.coverage.problems):
        raise ApplyError("The check after writing failed: the project now has read problems it did not have "
                         "before: " + "; ".join(str(p) for p in after.walk.problems[len(plan.coverage.problems):]))
    moved = {}
    for c in plan.changes:
        if "editor's copy" not in c.what:
            moved[(c.kind, c.old)] = moved.get((c.kind, c.old), 0) + 1
    for split in plan.splits:                       # a moved ID leaves its range as a command of one ID: 2 numbers
        for old, _ in split.moves:
            moved[(split.kind, old)] = moved.get((split.kind, old), 0) + 2
        for old, extra in split.copies:                 # an operand that moved is now read by `extra` more commands
            moved[(split.kind, old)] = moved.get((split.kind, old), 0) + extra
    news = {(k, n): (k, o) for k, o, n in plan.pairs}
    for kind, old, new in plan.pairs:
        for number in (old, new):
            _say(progress, f"Checking the result: searching for {kind} {number}")
            result = scan(after.walk, kind, number)
            edited = sum(len(h.slots) for h in result.hits) + len(result.conditions)
            if (kind, number) in news:
                expected = moved.get(news[(kind, number)], 0)
            else:
                expected = 0
            if edited != expected:
                raise ApplyError(f"The check after writing failed: {kind} {number} has {edited} uses that the "
                                 f"plan can edit, and the plan expected {expected}.")
            if number == old:
                left = sum(1 for i in plan.left if i.kind == kind and i.old == old and i.category != "computed")
                still = len(result.ranges) + len(result.scripts) + len(result.texts)
                if still != left:
                    raise ApplyError(f"The check after writing failed: {kind} {old} has {still} uses that the "
                                     f"plan could not edit, and the plan listed {left}.")


# --------------------------------------------------------------------------------------------
# undo
# --------------------------------------------------------------------------------------------

def _manifests(data: Path) -> list:
    """Every readable manifest, oldest first (by the order kept in the manifest, then by name)."""
    root = backups_folder(data)
    out = []
    if root.is_dir():
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            manifest = _read_manifest(folder)
            if manifest is not None:
                out.append(dict(manifest, folder=folder))
    out.sort(key=lambda m: (m["sequence"] if type(m.get("sequence")) is int else 0, m["operation"]))
    return out


def list_operations(project: Path) -> list:
    """The operations in the project's backup folder, oldest first: [{"operation", "status", "created", ...}]."""
    return _manifests(data_folder(Path(project)))


def _read_manifest(folder: Path) -> dict | None:
    """The manifest, or None when there is none. A newer, foreign or malformed manifest is an ApplyError."""
    try:
        manifest = json.loads((folder / MANIFEST).read_bytes().decode("utf-8"))
    except OSError:
        return None
    except ValueError:
        raise ApplyError(f"{folder.name}: the manifest is not valid JSON, so this backup cannot be used by "
                         "this tool. The original files are in that folder.") from None
    if not isinstance(manifest, dict) or manifest.get("file_type") != FILE_TYPE:
        raise ApplyError(f"{folder.name}: this is not an operation made by this tool.")
    if type(manifest.get("min_reader_version")) is not int or manifest["min_reader_version"] > SCHEMA_VERSION:
        raise ApplyError(f"{folder.name} was made by a newer version of this tool and cannot be read by this "
                         "one. Update the tool.")
    _check_fields(folder.name, manifest)
    return manifest


def _check_fields(name: str, manifest: dict) -> None:
    """The fields undo relies on must be there and of the right kind; anything else is kept and ignored."""
    def bad(what: str):
        raise ApplyError(f"{name}: the manifest is damaged ({what}), so this backup cannot be used by this tool. "
                         "The original files are in that folder.")
    if not isinstance(manifest.get("operation"), str) or not manifest["operation"]:
        bad("no operation name")
    if manifest.get("status") not in _STATUSES:
        bad("unknown status")
    files = manifest.get("files")
    if not isinstance(files, dict):
        bad("no list of files")
    for file_name, shas in files.items():
        if not isinstance(file_name, str) or file_name != Path(file_name).name or file_name in ("", ".", ".."):
            bad(f"{file_name!r} is not a plain file name")
        if not (isinstance(shas, dict) and isinstance(shas.get("before"), str) and isinstance(shas.get("after"), str)):
            bad(f"no checksums for {file_name}")
    failed = manifest.get("failed_files", [])
    if not (isinstance(failed, list) and all(isinstance(f, str) for f in failed)):
        bad("the list of files that failed")
    residual = manifest.get("residual", {})
    if not (isinstance(residual, dict) and all(isinstance(k, str) and (v is None or isinstance(v, str))
                                               for k, v in residual.items())):
        bad("the checksums left by a failed rollback")


def undo_blocker(project: Path, operation: dict, current: dict | None = None) -> str | None:
    """Why putting an operation back would be refused now, in a sentence, or None when it looks possible. Reads the
    files and writes nothing; `operation` is one of `list_operations`. It is a look ahead, not a promise: undo makes
    its own checks again, under the lock. `current` is a dict the caller may share between calls: {file name:
    checksum of the file now}, so that a long history reads each file once."""
    current = {} if current is None else current
    data = data_folder(Path(project))
    status = operation.get("status")
    if status == UNDONE:
        return "It was already put back."
    if status == ROLLED_BACK:
        return "It failed and your files were put back at once; there is nothing left to put back."
    broken = set(operation.get("failed_files", []))
    files = operation["files"]
    if status == ROLLBACK_FAILED and broken:
        files = {n: s for n, s in files.items() if n in broken}
    residual = operation.get("residual", {})
    folder = operation.get("folder")
    for name, shas in sorted(files.items()):
        if name not in current:
            try:
                current[name] = _sha((data / name).read_bytes())
            except OSError:
                return f"{name} cannot be read."
        now = current[name]
        if now == shas["before"]:
            continue                                        # already as it was: undo skips it
        if now not in (shas["after"], residual.get(name) if name in broken else None):
            return (f"{name} was changed after this change, so putting this one back would erase that. "
                    "Put back the later changes first.")
        if folder is not None:
            try:
                copy = (Path(folder) / name).read_bytes()
            except OSError:
                return f"The backup copy of {name} is missing, so this change cannot be put back."
            if _sha(copy) != shas["before"]:
                return f"The backup copy of {name} is damaged, so this change cannot be put back."
    return None


def undo_operation(project: Path, operation: str | None = None, *, writer: Callable = write_atomic,
                   progress: Callable | None = None) -> dict:
    """Restore the files of an operation (the latest that is not undone, by default). Returns its manifest."""
    data = data_folder(Path(project))
    if not backups_folder(data).is_dir():
        if operation is not None:
            raise ApplyError(f"There is no operation {operation!r} in the backups of this project.")
        raise ApplyError("There is nothing to undo: no applied operation was found in the backups of this project.")
    with _locked(data):
        return _undo_locked(data, operation, writer, progress)


def _undo_locked(data: Path, operation: str | None, writer: Callable, progress: Callable | None = None) -> dict:
    operations = _manifests(data)
    candidates = [o for o in operations if o["status"] in UNDOABLE]
    if operation is not None:
        picked = [o for o in operations if o["operation"] == operation]
        if not picked:
            raise ApplyError(f"There is no operation {operation!r} in the backups of this project.")
        if picked[0]["status"] == UNDONE:
            raise ApplyError(f"Operation {operation} was already undone.")
        if picked[0]["status"] == ROLLED_BACK:
            raise ApplyError(f"Operation {operation} was rolled back when it failed; nothing was left to undo.")
        chosen = picked[0]
    elif candidates:
        chosen = candidates[-1]
    else:
        raise ApplyError("There is nothing to undo: no applied operation was found in the backups of this project.")
    folder = chosen["folder"]
    broken = set(chosen.get("failed_files", []))            # a failed rollback may have left these half-written
    residual = chosen.get("residual", {})                   # what exactly it left, as a checksum
    to_write = {}
    files = chosen["files"]
    if chosen["status"] == ROLLBACK_FAILED and broken:      # the other files were never touched by the run: leave them
        files = {n: s for n, s in files.items() if n in broken}
    for number, (name, shas) in enumerate(sorted(files.items()), 1):
        _say(progress, f"Checking {name} against its backup", number, len(files))
        try:
            current = _sha((data / name).read_bytes())
        except OSError:
            raise ApplyError(f"{name} cannot be read, so the operation cannot be undone safely.") from None
        if current == shas["before"]:
            continue                                        # already as it was (an interrupted run)
        if name in broken and current != shas["after"] and current != residual.get(name):
            raise ApplyError(f"{name} was left in an unknown state by a rollback that failed, or was changed "
                             f"after that, so undo cannot tell whether restoring it would erase your work. "
                             f"Save a copy of the file as it is now, then copy the original from the backup folder {folder}.")
        if current != shas["after"] and name not in broken:
            raise ApplyError(f"{name} was changed after the operation (by you, the editor or another change). "
                             "Undoing now would erase those changes, so nothing was undone. Undo the later "
                             "change first, or copy the file you want from the backup folder by hand.")
        try:
            original = (folder / name).read_bytes()
        except OSError:
            raise ApplyError(f"The backup copy of {name} is missing from {folder}.") from None
        if _sha(original) != shas["before"]:
            raise ApplyError(f"The backup copy of {name} is damaged, so nothing was undone.")
        to_write[name] = original
    done = []
    try:
        for number, (name, original) in enumerate(to_write.items(), 1):
            _say(progress, f"Putting back {name}", number, len(to_write))
            writer(data / name, original)
            done.append(name)
    except OSError as e:
        raise ApplyError(f"{str(e)}\nSome files may already be restored ({', '.join(done) or 'none'}); the others "
                         "are not. Close the program that has them open and run undo again: files that are "
                         "already restored are skipped.") from e
    _update_manifest(folder, status=UNDONE, undone=datetime.now().isoformat(timespec="seconds"))
    return dict(chosen, status=UNDONE, restored=sorted(to_write))
