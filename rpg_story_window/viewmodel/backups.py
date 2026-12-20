"""The list of backups and Undo."""
from __future__ import annotations

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from rpg_story_adjuster.apply import (UNDOABLE, ROLLBACK_FAILED, ApplyError, list_operations, undo_blocker, undo_operation)
from rpg_story_adjuster.project import (ProjectError)

from .outcome import Outcome, _BACKUP_TROUBLE, short_files


@dataclass(frozen=True)
class Undoable:
    """What Undo would put back: `label` in a few words, empty when there is nothing; `problem` when the backups
    could not be read (then the label is empty too, and the problem says why)."""
    label: str = ""
    problem: str = ""
    operation: str = ""                      # its name in the backups: what Undo must be told to restore


def _what(operation: dict, fallback: str) -> str:
    """A change in a few words: "switch 24 -> 900", "your text edit in Map001.json"."""
    label = fallback
    if operation.get("kind") == "text":
        per_file = operation.get("lists_per_file")
        if isinstance(per_file, dict) and per_file:
            label = "your text edit in " + short_files(sorted(str(name) for name in per_file))
    pairs = operation.get("pairs")
    if operation.get("kind") == "renumber" and isinstance(pairs, list):
        label = ", ".join(f"{p[0]} {p[1]} -> {p[2]}" for p in pairs if isinstance(p, list) and len(p) == 3) or label
    return label


_STATE_WORDS = {"applied": "Applied", "undone": "Put back", "rolled-back": "Failed, files put back at once",
                "applying": "Interrupted", "rollback-failed": "Failed, some files not put back"}


@dataclass(frozen=True)
class BackupRow:
    """One change in the backups, for the list: what the person reads, and what Undo needs to be told."""
    operation: str                           # its name in the backups
    when: str                                # "2026-12-16 14:03"
    what: str
    state: str                               # a few words
    files: tuple                             # the files it changed
    detail: str                              # sentences for the selected row
    can_put_back: bool                       # the button is enabled (Undo still checks again)
    undoable: bool = False                   # Undo would consider it: not already put back, not a failed one


@dataclass(frozen=True)
class BackupList:
    rows: tuple = ()                         # newest first
    problem: str = ""                        # the backups could not be read (then there are no rows)


def backup_rows(path) -> BackupList:
    """Every change in the project's backups, newest first, each with a plain-words state and whether it can be put
    back now. Reads only; never raises."""
    try:
        operations = list_operations(Path(path))
        seen: dict = {}                                     # each file is read once for the whole list
        rows = [_row(Path(path), o, seen) for o in reversed(operations)]
    except ProjectError as e:
        return BackupList(problem=str(e))
    except ApplyError as e:
        return BackupList(problem=" ".join(str(e).splitlines()))
    except OSError as e:
        return BackupList(problem=_BACKUP_TROUBLE.format(error=e))
    return BackupList(tuple(rows))


def _row(path: Path, o: dict, seen: dict) -> BackupRow:
    created = str(o.get("created", ""))
    when = created.replace("T", " ")[:16] or str(o.get("operation", ""))
    files = tuple(sorted(o.get("files", {})))
    blocker = undo_blocker(path, o, seen)
    sentences = [f"Changed {len(files)} {'file' if len(files) == 1 else 'files'}: {short_files(files)}."]
    if o.get("reason") and o.get("status") in ("rolled-back", "rollback-failed"):
        sentences.append("What went wrong: " + " ".join(str(o["reason"]).splitlines()[:2]))
    sentences.append(blocker or ("Putting it back restores the files of this change from the backup that was "
                                 "made when it was applied (no new backup is made). Close RPG Maker MZ first."))
    return BackupRow(str(o.get("operation", "")), when, _what(o, "a change"),
                     _STATE_WORDS.get(o.get("status"), str(o.get("status"))), files, " ".join(sentences),
                     blocker is None, o.get("status") in UNDOABLE)


def last_change(path) -> Undoable:
    """The operation `undo_last` would pick: the newest that Undo can still handle (applied, interrupted, or one
    whose rollback failed)."""
    try:
        operations = [o for o in list_operations(Path(path)) if o.get("status") in UNDOABLE]
    except ProjectError as e:
        return Undoable(problem=str(e))
    except ApplyError as e:
        return Undoable(problem=" ".join(str(e).splitlines()))
    except OSError as e:
        return Undoable(problem=_BACKUP_TROUBLE.format(error=e))
    if not operations:
        return Undoable()
    last = operations[-1]
    label = _what(last, "the last change")
    if last.get("status") == ROLLBACK_FAILED:
        label += " (it could not be fully put back: Undo finishes the job)"
    return Undoable(label, operation=str(last.get("operation", "")))


def undo_last(path, operation: str = "", progress: Callable | None = None) -> Outcome:
    """Put back the files of a change from its backup (`undo`'s own checks): the one named (what the person was
    asked about), or the latest. Never raises."""
    try:
        done = undo_operation(Path(path), operation or None, progress=progress)
    except ProjectError as e:
        return Outcome(False, (str(e),))
    except ApplyError as e:
        return Outcome(False, tuple(str(e).splitlines()))
    except OSError as e:
        return Outcome(False, (_BACKUP_TROUBLE.format(error=e),))
    files = done["restored"]
    return Outcome(True, (f"Undone: {len(files)} {'file' if len(files) == 1 else 'files'} put back"
                          f"{' (' + ', '.join(files) + ')' if files else ''}.",))
