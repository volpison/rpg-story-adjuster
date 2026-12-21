"""Giving a switch or variable a new number: preview, apply (all writing is done by `apply`)."""
from __future__ import annotations

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from rpg_story_adjuster import report
from rpg_story_adjuster.apply import (ApplyError, apply_plan)
from rpg_story_adjuster.plan import make_plan
from rpg_story_adjuster.project import (ProjectError, data_folder, read_snapshot)
from rpg_story_adjuster.project import report as say

from .outcome import Outcome, _BACKUP_TROUBLE, short_files
from .tree import Loaded


# --------------------------------------------------------------------------------------------
# giving a switch or variable a new number: preview, apply, undo (all writing is done by `apply`)
# --------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Preview:
    """What a change would do, for people, and the plan that `apply` would run."""
    folder: Path
    plan: object                             # plan.Plan
    lines: tuple                             # the preview text, as `plan` prints it
    can_apply: bool                          # the plan has no conflicts and something to change
    needs_confirmation: bool                 # it leaves uses on the old number, or the search had holes
    parts: dict = field(default_factory=dict, compare=False, repr=False)   # what was read: `apply` reuses it


def parse_number(text: str):
    """A whole number typed in a box: digits only (no sign, no spaces inside), more than 0. None otherwise."""
    text = text.strip()
    if not text or any(ch not in "0123456789" for ch in text):
        return None
    try:
        number = int(text)
    except ValueError:                       # more digits than Python converts
        return None
    return number if number > 0 else None


def describe_progress(text: str, done: int | None = None, total: int | None = None) -> str:
    """One line for the progress dialog: what is happening, and "(3 of 20)" when the files are counted."""
    if done is not None and total:
        return f"{text} ({done} of {total})"
    return text + "…"


def apply_enabled(preview: Preview, confirmed: bool) -> bool:
    """Whether the Apply button may be pressed: the plan can be applied and, when it asks for it, was confirmed."""
    return preview.can_apply and (confirmed or not preview.needs_confirmation)


def preview_change(path, kind: str, old: int, new: int, previous: Loaded | None = None,
                   progress: Callable | None = None) -> Preview:
    """Read the project afresh and plan giving `kind` `old` the number `new`. Changes nothing. May raise
    ProjectError (the folder is not a project)."""
    try:
        reuse = previous.parts if previous is not None and previous.folder == data_folder(Path(path)) else None
        snapshot = read_snapshot(Path(path), reuse, progress=progress)       # files unchanged since `previous` are not parsed again
    except OSError as e:                     # e.g. the folder can no longer be listed
        raise ProjectError(f"The project could not be read ({e.strerror or e}). Check that you may read the game "
                           "folder and that no other program is holding it open, then try again.") from None
    say(progress, "Making the plan")
    plan = make_plan(snapshot.walk, [(kind, old, new)], snapshot.limits, snapshot.signatures)
    return Preview(Path(path), plan, tuple(report.render_plan(plan)),
                   plan.ok and bool(plan.changes or plan.splits), plan.needs_confirmation, snapshot.parts)


def apply_change(preview: Preview, confirm: bool, progress: Callable | None = None) -> Outcome:
    """Apply a preview with `apply`'s own checks, backup and verification. Never raises: a refusal is an Outcome
    whose sentences say what happened and what to do."""
    try:
        result = apply_plan(preview.folder, preview.plan, confirm=confirm, previous=preview.parts, progress=progress)
    except ProjectError as e:
        return Outcome(False, (str(e),))
    except ApplyError as e:
        return Outcome(False, tuple(str(e).splitlines()))
    except OSError as e:
        return Outcome(False, (_BACKUP_TROUBLE.format(error=e),))
    files = result["files"]
    lines = [f"Done: {result['numbers']} {'number' if result['numbers'] == 1 else 'numbers'} changed in "
             f"{len(files)} {'file' if len(files) == 1 else 'files'} ({short_files(files)})."]
    if result.get("splits"):
        lines.append(f"{result['splits']} {'range' if result['splits'] == 1 else 'ranges'} of IDs split into "
                     "several commands.")
    lines.append("Checked after writing: the files the plan did not name are unchanged, the uses the plan moved no "
                 "longer name the old number, and the new number holds exactly the uses that moved to it.")
    if any(item.category != "computed" for item in preview.plan.left):
        lines.append("As you confirmed, some uses stay on the old number (see the preview): look at them yourself.")
    if preview.plan.incomplete:
        lines.append("The search had gaps (a file that could not be read, or commands the tool does not know), so "
                     "other uses of the old number may remain: see the notes in the preview.")
    lines.append("Backup of the originals: " + str(result["folder"]))
    lines.append("To put everything back: Edit > Undo and backups.")
    return Outcome(True, tuple(lines))
