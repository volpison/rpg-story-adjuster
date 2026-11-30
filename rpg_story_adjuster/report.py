"""A scan result as text for people. Pure: result in, lines out."""
from __future__ import annotations

from rpg_story_adjuster.commands import table
from rpg_story_adjuster.model import Problem
from rpg_story_adjuster.scan import NOT_SEARCHED, ScanResult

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
            lines.append(f"  {_place(h.label, h.file)} · {_where(h)} · {h.command}: {_USE[h.use]}")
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
            lines.append(f"  {r.label} · command {r.index + 1} · {r.command}: IDs {r.first} to {r.last}")
    if result.conditions:
        lines.append("")
        lines.append(f"{name} is also a condition or trigger in {len(result.conditions)} "
                     f"{'place' if len(result.conditions) == 1 else 'places'}:")
        for c in sorted(result.conditions, key=lambda c: (c.file, c.path)):
            lines.append(f"  {c.file} · {_place(c.label, c.file)} · {c.what}")
    if result.scripts or result.texts:
        lines.append("")
        lines.append(f"{name} is named in {len(result.scripts)} script "
                     f"{'place' if len(result.scripts) == 1 else 'places'} and {len(result.texts)} message text "
                     f"{'place' if len(result.texts) == 1 else 'places'} "
                     "(found by reading the text; they are listed, not edited by this version):")
        for t in sorted(result.scripts + result.texts, key=lambda t: (t.file, t.path)):
            lines.append(f"  {t.file} · {_place(t.label, t.file)} · {_where(t)} · {t.command}: "
                         f"{_text_how(t)}{_in(t)}  {t.snippet}")
    if result.dynamic:
        lines.append("")
        lines.append(f"{len(result.dynamic)} {'place builds' if len(result.dynamic) == 1 else 'places build'} "
                     f"a {result.kind} number that is not a plain number, so it may or may not be "
                     f"{name} (not counted as hits):")
        for t in sorted(result.dynamic, key=lambda t: (t.file, t.path)):
            lines.append(f"  {t.file} · {_place(t.label, t.file)} · {_where(t)} · {t.command}: "
                         f"{t.snippet}{_in(t)}")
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
