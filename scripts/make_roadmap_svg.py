"""Draw docs/roadmap.svg from ROADMAP.md, so the picture can never disagree with the roadmap.

The roadmap is the only place where the plan is written. This script reads two things from it:
  * the one-line summary of each phase, from the "The road, in one picture" block
    (lines like `Phase 1  read ................... records, walker, scanner`), and
  * the ticked and unticked boxes (`- [x]` / `- [ ]`) in each `## Phase N` section.

A phase with every box ticked is done; the first phase that is not done is the current one; the rest are
later. To update the picture at a checkpoint, tick the boxes in ROADMAP.md and run:

    python scripts/make_roadmap_svg.py            # rewrite docs/roadmap.svg
    python scripts/make_roadmap_svg.py --check    # exit 1 if the picture is out of date (the tests do this)

Standard library only; it reads and writes UTF-8 explicitly.
"""
from __future__ import annotations

import re
import sys
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape as esc

ROOT = Path(__file__).resolve().parent.parent
ROADMAP = ROOT / "ROADMAP.md"
OUTPUT = ROOT / "docs" / "roadmap.svg"

W, H = 1400, 470
MARGIN, GAP = 28, 12
CARD_Y, CARD_H = 150, 270
INK, MUTED = "#1F2933", "#52606D"
STYLES = {
    "done": dict(fill="#E3F4EA", stroke="#2E7D4F", tag="#2E7D4F", label="done"),
    "now": dict(fill="#E4EEFB", stroke="#2F6FB5", tag="#2F6FB5", label="now"),
    "later": dict(fill="#F1F1EE", stroke="#7B8794", tag="#52606D", label="later"),
}

_PICTURE = re.compile(r"^\s*Phase (\d+)\s+(.+?)\s*\.{3,}\s*(.+?)\s*$")
_SECTION = re.compile(r"^## Phase (\d+)\b.*$", re.MULTILINE)
_BOX = re.compile(r"^- \[([ xX])\] ", re.MULTILINE)


class RoadmapError(Exception):
    """The roadmap is not in the shape this script reads. The text says what to fix."""


def parse(markdown: str) -> list:
    """[(number, name, summary, ticked, total)] in phase order."""
    summaries = {}
    for line in markdown.splitlines():
        m = _PICTURE.match(line)
        if m:
            summaries[int(m.group(1))] = (m.group(2), re.sub(r"\s*(done|now)\s*$", "", m.group(3)).strip())
    if not summaries:
        raise RoadmapError("ROADMAP.md has no phase summary lines like `Phase 1  read ........ what it does` "
                           "in its 'The road, in one picture' block.")
    sections = list(_SECTION.finditer(markdown))
    counts = {}
    for i, m in enumerate(sections):
        end = sections[i + 1].start() if i + 1 < len(sections) else len(markdown)
        body = markdown[m.end():end]
        body = re.split(r"^## ", body, maxsplit=1, flags=re.MULTILINE)[0]
        boxes = _BOX.findall(body)
        counts[int(m.group(1))] = (sum(1 for b in boxes if b != " "), len(boxes))
    missing = sorted(set(summaries) ^ set(counts))
    if missing:
        raise RoadmapError(f"Phases {missing} appear in the picture block or in a '## Phase N' section, not both.")
    return [(n, *summaries[n], *counts[n]) for n in sorted(summaries)]


def statuses(phases: list) -> list:
    """'done' for a phase with every box ticked, 'now' for the first that is not, 'later' for the rest."""
    result, found = [], False
    for _, _, _, ticked, total in phases:
        if total and ticked == total:
            result.append("done")
        elif not found:
            result.append("now")
            found = True
        else:
            result.append("later")
    return result


def render(phases: list) -> str:
    kinds = statuses(phases)
    n = len(phases)
    card_w = (W - 2 * MARGIN - (n - 1) * GAP) // n
    done = sum(1 for k in kinds if k == "done")
    out = []
    a = out.append
    a(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" '
      f'font-family="Segoe UI, Helvetica, Arial, sans-serif" role="img" aria-labelledby="t d">')
    a('<title id="t">RPG Story Adjuster roadmap</title>')
    a(f'<desc id="d">{done} of {n} phases done. ' + " ".join(
        f"Phase {p[0]}, {p[1]}: {STYLES[k]['label']}, {p[3]} of {p[4]} steps." for p, k in zip(phases, kinds))
      + '</desc>')
    a(f'<rect width="{W}" height="{H}" fill="#FAFAF7"/>')
    a(f'<text x="{MARGIN}" y="48" font-size="28" font-weight="700" fill="{INK}">RPG Story Adjuster: the road</text>')
    a(f'<text x="{MARGIN}" y="76" font-size="15" fill="{MUTED}">Drawn from ROADMAP.md by scripts/make_roadmap_svg.py; '
      f'a tick in the roadmap moves the picture.</text>')
    lx = MARGIN
    for kind in ("done", "now", "later"):
        s = STYLES[kind]
        a(f'<rect x="{lx}" y="98" width="16" height="16" rx="4" fill="{s["fill"]}" stroke="{s["stroke"]}" stroke-width="2"/>')
        a(f'<text x="{lx + 24}" y="111" font-size="13" fill="{MUTED}">{s["label"]}</text>')
        lx += 90
    ty = 134
    x_end = MARGIN + n * card_w + (n - 1) * GAP
    a(f'<line x1="{MARGIN}" y1="{ty}" x2="{x_end - 6}" y2="{ty}" stroke="#7B8794" stroke-width="3"/>')
    a(f'<path d="M{x_end} {ty} l-12 -7 v14 z" fill="#7B8794"/>')
    for i, ((number, name, summary, ticked, total), kind) in enumerate(zip(phases, kinds)):
        s = STYLES[kind]
        x = MARGIN + i * (card_w + GAP)
        cx = x + card_w / 2
        a(f'<line x1="{cx}" y1="{ty}" x2="{cx}" y2="{CARD_Y}" stroke="{s["stroke"]}" stroke-width="2"/>')
        a(f'<circle cx="{cx}" cy="{ty}" r="7" fill="{s["stroke"]}"/>')
        a(f'<rect x="{x}" y="{CARD_Y}" width="{card_w}" height="{CARD_H}" rx="12" fill="{s["fill"]}" '
          f'stroke="{s["stroke"]}" stroke-width="{3 if kind == "now" else 2}"/>')
        a(f'<rect x="{x + 12}" y="{CARD_Y + 12}" width="28" height="24" rx="12" fill="{s["tag"]}"/>')
        a(f'<text x="{x + 26}" y="{CARD_Y + 29}" font-size="13" font-weight="700" fill="#FFFFFF" '
          f'text-anchor="middle">{number}</text>')
        a(f'<text x="{x + 12}" y="{CARD_Y + 64}" font-size="17" font-weight="700" fill="{INK}">{esc(name)}</text>')
        y = CARD_Y + 90
        for line in textwrap.wrap(summary, width=max(14, card_w // 8))[:7]:
            a(f'<text x="{x + 12}" y="{y}" font-size="13" fill="{INK}">{esc(line)}</text>')
            y += 20
        progress = f"{ticked} of {total} steps" if total else "no steps yet"
        a(f'<text x="{x + 12}" y="{CARD_Y + CARD_H - 14}" font-size="12" font-weight="600" '
          f'fill="{s["tag"]}">{esc(progress)}</text>')
    a(f'<text x="{MARGIN}" y="{H - 16}" font-size="12" fill="{MUTED}">Steps are the checkboxes of each phase in '
      f'ROADMAP.md. A phase is done when every box is ticked; the first phase that is not done is the current one.</text>')
    a("</svg>")
    return "\n".join(out) + "\n"


def build(markdown: str) -> str:
    return render(parse(markdown))


def main(argv: list) -> int:
    expected = build(ROADMAP.read_text(encoding="utf-8"))
    if "--check" in argv:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.is_file() else ""
        if current != expected:
            print("docs/roadmap.svg is out of date. Run: python scripts/make_roadmap_svg.py")
            return 1
        print("docs/roadmap.svg is up to date.")
        return 0
    OUTPUT.write_text(expected, encoding="utf-8", newline="\n")
    print(f"written {OUTPUT.relative_to(ROOT)} ({len(expected)} bytes)")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except RoadmapError as e:
        print(f"Cannot draw the roadmap: {e}")
        sys.exit(2)
