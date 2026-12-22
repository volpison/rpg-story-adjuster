"""The rule `autorun-never-ends`."""
from __future__ import annotations

from rpg_story_adjuster.lint.codes import AUTORUN, PLUGIN_COMMAND
from rpg_story_adjuster.lint.effects import _can_end
from rpg_story_adjuster.lint.pages import _shadowed
from rpg_story_adjuster.lint.report import Finding


def _autorun_never_ends(pages: list) -> list:
    out = []
    for page in pages:
        if page.trigger != AUTORUN or page.has_item_or_actor or _shadowed(page) or _can_end(page):
            continue
        if not page.is_common and not any(record.code != 0 for record in page.cl.records):
            continue                             # an empty map page is never started by the engine; an autorun
                                                 # common event is, even when empty
        if not page.extra:
            why = "it has no condition, so it starts again as soon as it ends"
        else:
            why = f"it runs while {' and '.join(page.words)}, and nothing in it turns that off"
        plugins = sum(1 for record in page.records if record.code == PLUGIN_COMMAND)
        hint = (f" It has {plugins} plugin command{'s' if plugins != 1 else ''}, which the tool cannot read and "
                "which may end it.") if plugins else ""
        if page.started_ids:
            numbers = ", ".join(str(n) for n in page.started_ids)
            hint += (f" It starts event {numbers} of this map with a script; that event was looked at and does not "
                     "end it either.")
        out.append(Finding(
            "autorun-never-ends", page.cl.file, page.cl.label, page.cl.path,
            f"is an autorun page and {why}: once it starts, the game cannot get past it (autorun stops the "
            f"player and every other event until the page ends, and this one runs again and again).{hint}"))
    return out
