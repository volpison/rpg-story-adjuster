"""The rule `switch-left-on`."""
from __future__ import annotations

from rpg_story_adjuster.lint.codes import AUTORUN, PARALLEL
from rpg_story_adjuster.lint.effects import _stricter, _turns_off, _writes
from rpg_story_adjuster.lint.pages import _Page, _shadowed
from rpg_story_adjuster.lint.report import Finding


def _switch_left_on(pages: list) -> list:
    by_event: dict = {}
    for page in pages:
        if page.event_key[0].startswith("Map"):
            by_event.setdefault(page.event_key, []).append(page)
    out = []
    for group in by_event.values():
        group.sort(key=lambda p: p.order)
        group = [p for p in group if not _shadowed(p)]      # a page that a later one always overrides never runs
        for index, page in enumerate(group):
            if page.trigger not in (AUTORUN, PARALLEL):
                continue                         # only a page that runs by itself can keep a switch on
            found = _left_on(page, group[index + 1:])
            if found is not None:
                out.append(found)
    return out


def _left_on(page: _Page, later_pages: list):
    for switch in page.switches:
        if _turns_off(page, switch):
            continue
        for later in later_pages:
            if switch not in later.switches or not _turns_off(later, switch):
                continue
            stricter = [(k, w) for k, w in later.extra if _stricter(k, page)]
            if not stricter or any(k[0] in ("item", "actor") for k, _ in stricter):
                continue                         # no stricter condition, or one this rule cannot judge
            how = [_writes(page, k) for k, _ in stricter]
            if all(h == "sets" for h in how):
                continue                         # the page itself makes the later page's conditions true: a sequence
            needs = " and ".join(w for _, w in stricter)
            hint = ""
            if "computes" in how:
                hint = (" This page writes that variable from a value that is not known here; if it ends up too low, "
                        "nothing turns the switch off.")
            return Finding(
                "switch-left-on", page.cl.file, page.cl.label, page.cl.path,
                f"runs while switch {switch} is on and never turns it off. Page {later.order + 1} does turn it "
                f"off, but only when {needs}. While that is not so, this page keeps running and the switch "
                f"stays on.{hint}")
    return None
