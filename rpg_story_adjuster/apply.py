"""Apply a plan to a game's data folder, and undo it. The only module that writes to a game project.

The order is fixed, and each step is a promise:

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

`undo_operation` restores the files of an applied operation from its backup, but only when each file is still
exactly as the operation left it (or as it was before, after an interrupted run); otherwise it refuses, because
restoring would erase changes made since.

The manifest is a data format (CONVENTIONS section 3): it has a file type, a schema version and the oldest
reader version that can use it, a newer file is refused with a plain message, and unknown fields are kept
when the manifest is updated.
"""
from __future__ import annotations

import hashlib
import json
import secrets
from datetime import datetime
from pathlib import Path
from typing import Callable

from rpg_story_adjuster import __version__
from rpg_story_adjuster.jsonio import WriteError, write_atomic
from rpg_story_adjuster.patch import IntPatch, PatchError, patch_ints
from rpg_story_adjuster.plan import Plan
from rpg_story_adjuster.project import ProjectError, data_folder, event_file_names, read_snapshot
from rpg_story_adjuster.scan import scan

BACKUP_DIR = (".story-adjuster", "backups")
MANIFEST = "manifest.json"
FILE_TYPE = "rpg-story-adjuster-operation"
SCHEMA_VERSION = 1                       # what this version writes
MIN_READER_VERSION = 1                   # the oldest schema this version can still read

APPLYING, APPLIED, ROLLED_BACK, UNDONE = "applying", "applied", "rolled-back", "undone"


class ApplyError(Exception):
    """Nothing (more) was changed, or what was changed was put back. The text is meant for the user."""


def _sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def backups_folder(data: Path) -> Path:
    return Path(data).joinpath(*BACKUP_DIR)


# --------------------------------------------------------------------------------------------
# apply
# --------------------------------------------------------------------------------------------

def apply_plan(project: Path, plan: Plan, *, confirm: bool = False, now: datetime | None = None,
               writer: Callable = write_atomic) -> dict:
    """Apply `plan` to the project. Returns {"operation", "folder", "files", "numbers"} or raises ApplyError."""
    _refuse_unless_ready(plan, confirm)
    data = data_folder(Path(project))
    originals = _check_signatures(data, plan)
    changed = _patched_files(originals, plan)                 # {name: new bytes}, only files that really change
    if not changed:
        raise ApplyError("The files already hold the new numbers, so there is nothing to write.")
    when = now or datetime.now()
    operation = when.strftime("%Y%m%d-%H%M%S") + "-" + secrets.token_hex(2)
    folder = backups_folder(data) / operation
    manifest = {
        "file_type": FILE_TYPE, "schema_version": SCHEMA_VERSION, "min_reader_version": MIN_READER_VERSION,
        "tool_version": __version__, "operation": operation, "created": when.isoformat(timespec="seconds"),
        "status": APPLYING, "pairs": [list(p) for p in plan.pairs], "numbers": len(plan.changes),
        "files": {name: {"before": _sha(originals[name]), "after": _sha(new)} for name, new in changed.items()},
    }
    _write_backup(folder, changed, originals, manifest)
    try:
        for name, new in changed.items():
            writer(data / name, new)
        _verify(data, plan, originals, changed)
    except (OSError, ApplyError, ProjectError) as e:
        failed = _restore(data, folder, list(changed), manifest)    # a half-written file is restored as well
        _update_manifest(folder, status=ROLLED_BACK, reason=str(e))
        suffix = ("Your files were put back as they were." if not failed else
                  f"Some files could NOT be put back ({', '.join(failed)}). Copy them from {folder} by hand.")
        raise ApplyError(f"{e}\n{suffix}") from None
    _update_manifest(folder, status=APPLIED)
    return {"operation": operation, "folder": folder, "files": sorted(changed), "numbers": len(plan.changes)}


def _refuse_unless_ready(plan: Plan, confirm: bool) -> None:
    if not plan.ok:
        raise ApplyError("This plan cannot be applied: " + " ".join(plan.conflicts or ["it has no numbers."]))
    if not plan.changes:
        raise ApplyError("There is nothing to change: the old numbers are not used anywhere that was searched.")
    if not plan.signatures:
        raise ApplyError("This plan does not say which files it was built from, so it cannot be checked "
                         "against the project. Make the plan again.")
    if plan.needs_confirmation and not confirm:
        raise ApplyError("This plan leaves some uses of the old numbers where they are, or was built from an "
                         "incomplete search (see the preview). Applying it anyway needs your confirmation.")


def _check_signatures(data: Path, plan: Plan) -> dict:
    """The bytes of every file the plan depends on, after checking each against its signature."""
    originals = {}
    names = set(plan.signatures)
    for name in sorted(names):
        try:
            raw = (data / name).read_bytes()
        except OSError:
            raise ApplyError(f"{name} cannot be read now, but the plan was made from it. Make the plan again.") \
                from None
        if _sha(raw) != plan.signatures[name]:
            raise ApplyError(f"{name} changed after the plan was made (the RPG Maker editor may have saved it). "
                             "Nothing was written. Close the editor and make the plan again.")
        originals[name] = raw
    appeared = sorted(set(event_file_names(data)) - names)
    if appeared:
        raise ApplyError(f"{', '.join(appeared)} appeared after the plan was made. Nothing was written. "
                         "Make the plan again.")
    return originals


def _patched_files(originals: dict, plan: Plan) -> dict:
    per_file: dict = {}
    for c in plan.changes:
        per_file.setdefault(c.file, []).append(IntPatch(c.path, c.old, c.new))
    changed = {}
    for name in sorted(per_file):
        if name not in originals:
            raise ApplyError(f"{name} is in the plan but not among the files it was built from. Make the plan again.")
        try:
            patched = patch_ints(originals[name], per_file[name])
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


def _update_manifest(folder: Path, **fields) -> None:
    """Rewrite the manifest with some fields changed, keeping every other field (also unknown ones)."""
    try:
        manifest = json.loads((folder / MANIFEST).read_bytes().decode("utf-8"))
        manifest.update(fields)
        write_atomic(folder / MANIFEST, _manifest_bytes(manifest))
    except (OSError, ValueError):
        pass                                            # the backup files themselves are what matter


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

def _verify(data: Path, plan: Plan, originals: dict, changed: dict) -> None:
    """Rescan the written project and compare it with the plan. Raises ApplyError at the first difference."""
    after = read_snapshot(data)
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
    news = {(k, n): (k, o) for k, o, n in plan.pairs}
    for kind, old, new in plan.pairs:
        for number in (old, new):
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

def list_operations(project: Path) -> list:
    """The operations in the project's backup folder, oldest first: [{"operation", "status", "created", ...}]."""
    data = data_folder(Path(project))
    root = backups_folder(data)
    out = []
    if root.is_dir():
        for folder in sorted(p for p in root.iterdir() if p.is_dir()):
            manifest = _read_manifest(folder)
            if manifest is not None:
                out.append(dict(manifest, folder=folder))
    return out


def _read_manifest(folder: Path) -> dict | None:
    """The manifest, or None when there is none. A newer or foreign manifest is an ApplyError, not a guess."""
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
    return manifest


def undo_operation(project: Path, operation: str | None = None, *, writer: Callable = write_atomic) -> dict:
    """Restore the files of an operation (the latest that is not undone, by default). Returns its manifest."""
    data = data_folder(Path(project))
    operations = list_operations(data)
    candidates = [o for o in operations if o.get("status") in (APPLIED, APPLYING)]
    if operation is not None:
        picked = [o for o in operations if o["operation"] == operation]
        if not picked:
            raise ApplyError(f"There is no operation {operation!r} in the backups of this project.")
        if picked[0].get("status") == UNDONE:
            raise ApplyError(f"Operation {operation} was already undone.")
        if picked[0].get("status") == ROLLED_BACK:
            raise ApplyError(f"Operation {operation} was rolled back when it failed; nothing was left to undo.")
        chosen = picked[0]
    elif candidates:
        chosen = candidates[-1]
    else:
        raise ApplyError("There is nothing to undo: no applied operation was found in the backups of this project.")
    folder = chosen["folder"]
    plan_files = chosen.get("files", {})
    to_write = {}
    for name, shas in sorted(plan_files.items()):
        try:
            current = _sha((data / name).read_bytes())
        except OSError:
            raise ApplyError(f"{name} cannot be read, so the operation cannot be undone safely.") from None
        if current == shas["before"]:
            continue                                        # already as it was (an interrupted run)
        if current != shas["after"]:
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
        for name, original in to_write.items():
            writer(data / name, original)
            done.append(name)
    except OSError as e:
        raise ApplyError(f"{str(e)}\nSome files may already be restored ({', '.join(done) or 'none'}). "
                         "Run undo again once the problem is fixed.") from e
    _update_manifest(folder, status=UNDONE, undone=datetime.now().isoformat(timespec="seconds"))
    return dict(chosen, status=UNDONE, restored=sorted(to_write))
