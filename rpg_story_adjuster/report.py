"""A scan result as text for people. Pure: result in, lines out."""
from __future__ import annotations

from rpg_story_adjuster.commands import table
from rpg_story_adjuster.model import Problem
from rpg_story_adjuster.plan import Plan
from rpg_story_adjuster.scan import NOT_SEARCHED, ScanResult
from rpg_story_adjuster.textplan import PREVIEW_LINES, REFUSALS_SHOWN

_USE = {"set": "sets it", "read": "reads it", "condition": "tests it"}
_NAME = {"switch": "Switch", "variable": "Variable"}


def render(result: ScanResult) -> list:
    name = f"{_NAME[result.kind]} {result.id}"
    cov = result.coverage
    lines = []
    if result.hits:
        places = "place" if len(result.hits) == 1 else "places"
        files = "file" if len(result.files) == 1 else "files"
        lines.append(f"{name} is used in {len(result.hits)} {places}, in {len(result.files)} {files}:")
        current = None
        for h in sorted(result.hits, key=lambda h: (h.file, h.path)):
            if h.file != current:
                current = h.file
                lines.append("")
                lines.append(h.file)
            lines.append(f"  {describe_hit(h)}")
    else:
        if result.scripts or result.texts or result.conditions:
            lines.append(f"{name} is not held in any command slot, but other places use it (below).")
        else:
            lines.append(f"{name} was not found in any place that was searched.")
    if result.ranges:
        lines.append("")
        lines.append(f"{name} is also inside a range of several IDs in {len(result.ranges)} "
                     f"{'place' if len(result.ranges) == 1 else 'places'} "
                     "(one number cannot be edited to move just this ID, so these are listed apart):")
        for r in sorted(result.ranges, key=lambda r: (r.file, r.path)):
            lines.append(f"  {describe_range(r)}")
    if result.conditions:
        lines.append("")
        lines.append(f"{name} is also a condition or trigger in {len(result.conditions)} "
                     f"{'place' if len(result.conditions) == 1 else 'places'}:")
        for c in sorted(result.conditions, key=lambda c: (c.file, c.path)):
            lines.append(f"  {c.file} · {describe_condition(c)}")
    if result.scripts or result.texts:
        lines.append("")
        lines.append(f"{name} is named in {len(result.scripts)} script "
                     f"{'place' if len(result.scripts) == 1 else 'places'} and {len(result.texts)} message text "
                     f"{'place' if len(result.texts) == 1 else 'places'} "
                     "(found by reading the text; they are listed, not edited by this version):")
        for t in sorted(result.scripts + result.texts, key=lambda t: (t.file, t.path)):
            lines.append(f"  {t.file} · {describe_text(t)}")
    if result.dynamic:
        lines.append("")
        lines.append(f"{len(result.dynamic)} {'place builds' if len(result.dynamic) == 1 else 'places build'} "
                     f"a {result.kind} number that is not a plain number, so it may or may not be "
                     f"{name} (not counted as hits):")
        for t in sorted(result.dynamic, key=lambda t: (t.file, t.path)):
            lines.append(f"  {t.file} · {describe_dynamic(t)}")
    lines.append("")
    routes = f" and {cov.route_lists} movement routes" if cov.route_lists else ""
    lines.append(f"Looked at {cov.commands} commands in {cov.lists} command lists{routes}.")
    # 505 only repeats the steps of a 205 (the engine ignores it), so it is not listed on its own
    gaps = [f"{n} x {table.KNOWN_GAPS[c].split(':')[0]}" for c, n in cov.gaps.items() if c != 505]
    if gaps:
        lines.append("Not searched, because they can hold an ID and are not read yet: " + "; ".join(gaps) + ".")
    if cov.unknown:
        lines.append("Commands this version does not know, so they were not looked at: "
                     + ", ".join(f"{n} x code {c}" for c, n in cov.unknown.items()) + ".")
    if cov.unknown_steps:
        lines.append("Movement route steps this version does not know, so they were not looked at: "
                     + ", ".join(f"{n} x step {c}" for c, n in cov.unknown_steps.items()) + ".")
    lines.append("Not searched in this version: " + "; ".join(NOT_SEARCHED) + ".")
    for problem in cov.problems:
        lines.append(f"Could not read: {problem}")
    return lines


def _coverage_notes(cov) -> list:
    """What a scan could not read or did not know (shared by the plan; the scan report words it its own way).
    Plugin commands are not listed here: every plugin game has them and the scan report names them."""
    notes = [f"Could not read: {problem}" for problem in cov.problems]
    if cov.unknown:
        notes.append("Commands this version does not know, so they were not looked at: "
                     + ", ".join(f"{n} x code {c}" for c, n in cov.unknown.items()) + ".")
    if cov.unknown_steps:
        notes.append("Movement route steps this version does not know, so they were not looked at: "
                     + ", ".join(f"{n} x step {c}" for c, n in cov.unknown_steps.items()) + ".")
    return notes


def describe_hit(h) -> str:
    """One use in a command slot, without its file: where, which command, and what it does with the ID."""
    return f"{_place(h.label, h.file)} · {_where(h)} · {h.command}: {_USE[h.use]}"


def describe_range(r) -> str:
    return f"{r.label} · command {r.index + 1} · {r.command}: IDs {r.first} to {r.last}"


def describe_condition(c) -> str:
    return f"{_place(c.label, c.file)} · {c.what}"


def describe_text(t) -> str:
    """A script or message text that names the ID, without its file."""
    return f"{_place(t.label, t.file)} · {_where(t)} · {t.command}: {_text_how(t)}{_in(t)}  {t.snippet}"


def describe_dynamic(t) -> str:
    return f"{_place(t.label, t.file)} · {_where(t)} · {t.command}: {t.snippet}{_in(t)}"


def _where(hit) -> str:
    return f"{'step' if hit.step else 'command'} {hit.index + 1}"


def _text_how(t) -> str:
    if t.where == "text":
        return "shows its value"
    return {"read": "reads it", "set": "sets it", "uses": "uses it"}[t.how]


def _in(t) -> str:
    return "" if t.context == "code" else f" (inside a {t.context}, so it may not run)"


def _place(label: str, file: str) -> str:
    """The label without its leading file name (the file is already a heading)."""
    prefix = f"{file} · "
    return label[len(prefix):] if label.startswith(prefix) else label


def problems_text(problems) -> list:
    return [str(p) for p in problems if isinstance(p, Problem)]


_LEFT_HEADS = {
    "range": "Ranges that contain an old number and could not be split (the reason is on each line)",
    "script": "Scripts that name an old number (not edited by this version)",
    "message": "Messages that show an old variable with \\V[n] (not edited by this version)",
    "computed": "Numbers built by a script, which may or may not be an old number (not checked)",
}


def _pieces_text(split) -> str:
    """`10 to 11, 99 (was 12), 13 to 15`."""
    was = {new: old for old, new in split.moves}
    out = []
    for a, b in split.pieces:
        if a == b and a in was:
            out.append(f"{a} (was {was[a]})")
        else:
            out.append(str(a) if a == b else f"{a} to {b}")
    return ", ".join(out)


def render_plan(plan: Plan) -> list:
    """A plan as text. Always says that nothing was changed."""
    lines = []
    pairs = ", ".join(f"{k} {o} -> {n}" for k, o, n in plan.pairs) or "(none)"
    lines.append(f"Plan: {pairs}")
    lines.append("This is a preview. Nothing in your project was changed.")
    if plan.conflicts:
        lines.append("")
        lines.append("This plan cannot be applied:")
        lines.extend(f"  {c}" for c in plan.conflicts)
    if plan.changes:
        lines.append("")
        files = plan.files
        places = []                                   # one line per place; a range of one has two numbers
        for c in plan.changes:
            key = (c.file, c.label, c.where, c.what, c.kind, c.old, c.new)
            if key not in places:
                places.append(key)
        lines.append(f"{len(places)} {'place' if len(places) == 1 else 'places'} would change "
                     f"({len(plan.changes)} {'number' if len(plan.changes) == 1 else 'numbers'}), "
                     f"in {len(files)} {'file' if len(files) == 1 else 'files'}:")
        current = None
        for file, label, where, what, kind, old, new in places:
            if file != current:
                current = file
                lines.append("")
                lines.append(file)
            lines.append(f"  {_place(label, file)} · {where} · {what}: {_NAME[kind].lower()} {old} -> {new}")
    elif not plan.conflicts and not plan.splits:
        lines.append("")
        lines.append("No numbers would change.")
    if plan.splits:
        lines.append("")
        count = len(plan.splits)
        lines.append(f"{count} {'range' if count == 1 else 'ranges'} of IDs would be split into several commands "
                     "(every other ID of the range is still set, in the same order):")
        for s in plan.splits:
            lines.append(f"  {s.file} · {_place(s.label, s.file)} · {s.where} · {s.command}: IDs {s.first} to "
                         f"{s.last} become {_pieces_text(s)}")
    for category, head in _LEFT_HEADS.items():
        items = [i for i in plan.left if i.category == category]
        if not items:
            continue
        lines.append("")
        lines.append(f"{head}: {len(items)}")
        for i in sorted(items, key=lambda i: (i.file, i.label, i.where)):
            lines.append(f"  {i.file} · {_place(i.label, i.file)} · {i.where} · {_NAME[i.kind].lower()} {i.old}: "
                         f"{i.detail}")
    notes = _coverage_notes(plan.coverage)
    if notes:
        lines.append("")
        lines.append("The search behind this plan was not complete, so uses of an old number may be missing:")
        lines.extend(f"  {n}" for n in notes)
    if plan.needs_confirmation:
        lines.append("")
        reasons = []
        if any(i.category != "computed" for i in plan.left):
            reasons.append("would leave the uses listed above on the old number")
        if plan.incomplete:
            reasons.append("was built from an incomplete search")
        lines.append(f"Applying this plan {' and '.join(reasons)}, so it will ask you to confirm first.")
    for w in plan.warnings:
        lines.append("")
        lines.append(f"Note: {w}")
    return lines


def render_text_plan(plan, *, applying: bool = False) -> list:
    """A text plan as lines. As a preview it says that nothing was changed; before an apply it says nothing of the
    kind (the apply follows), except that a refused plan wrote nothing."""
    n = len(plan.changes)
    lines = [] if applying else ["This is a preview. Nothing in your project was changed."]
    if plan.refusals:
        lines += ["", "These texts cannot be applied:"] if lines else ["These texts cannot be applied:"]
        lines += [f"  {r}" for r in plan.refusals[:REFUSALS_SHOWN]]
        if len(plan.refusals) > REFUSALS_SHOWN:
            lines.append(f"  ... and {len(plan.refusals) - REFUSALS_SHOWN} more, most likely for the same reason.")
        if any("no `#! base` line" in r for r in plan.refusals):
            lines += ["", "Texts printed by an older version of the tool have no `#! base` line. Print again "
                      "(`print PROJECT --out FOLDER` overwrites the files there) and redo your edits."]
        if applying:
            lines += ["", "Nothing was written."]
        return lines
    files = len(plan.files)
    lines.append(f"{files} {'file' if files == 1 else 'files'} read, {plan.lists} command "
                 f"{'list' if plan.lists == 1 else 'lists'}.")
    if not plan.changes:
        lines += ["", "The text says what the project already has, so there is nothing to change."]
        return lines
    lines.append(f"{n} command {'list' if n == 1 else 'lists'} would change:")
    for change in plan.changes:
        lines += ["", f"{change.label}: {change.added} added, {change.removed} removed"]
        shown = change.diff[:PREVIEW_LINES]
        lines += [f"    {line}" for line in shown]
        if len(change.diff) > len(shown):
            lines.append(f"    ... and {len(change.diff) - len(shown)} more lines")
        lines += [f"  Warning: this list {w}" for w in change.warnings]
    return lines

