"""Story lint: things in the event logic that are probably forgotten, found without running the game.

Read-only and pure: it takes the parsed files and their walk (as `explore` does) and returns findings. It never
changes anything and never claims a bug: a finding is "look here", and the report says what it could not look at
(plugin commands, scripts that compute a picture number), so that "no finding" never means "not looked at".

Five rules: two about pictures, two about pages that keep running and one about music:

* `picture-never-erased`   a picture number is shown somewhere and nothing in the project erases it.
* `pictures-partly-erased` one list shows several pictures and erases some of them, but not all: the classic
                           "delete all pictures" list that stops one short. A picture erased by a common event the
                           list calls counts as erased.
* `autorun-never-ends`     an autorun page (or autorun common event) with nothing in it that can make its own
                           conditions false: the game stops at it.
* `switch-left-on`         a parallel or autorun page needs a switch that it never turns off, while a later page of
                           the same event turns that switch off, but only under a stricter condition (for example a
                           variable value): while that condition is not met, the switch stays on.
* `music-not-restored`     a list saves the music (Save BGM), then plays other music or fades it out, and nothing
                           after that (in the list or a common event it calls) plays the saved music again.

The rules read the command codes of the standard engine (Show Picture 231, Erase Picture 235, Control Switches 121,
Control Self Switch 123, Control Variables 122, Erase Event 214, Transfer Player 201, Game Over 353, Return to Title
354, Play BGM 241, Fadeout BGM 242, Save BGM 243, Replay BGM 244, Common Event 117 and the script lines
355 / 655). Nothing here is guessed from names.
"""
from __future__ import annotations

from rpg_story_adjuster.lint.autorun import _autorun_never_ends
from rpg_story_adjuster.lint.leftover import _switch_left_on
from rpg_story_adjuster.lint.music import _music_not_restored
from rpg_story_adjuster.lint.pages import _pages
from rpg_story_adjuster.lint.pictures import (
    _common_events, _Erases, _pictures_never_erased, _pictures_partly_erased, _Reach)
from rpg_story_adjuster.lint.report import LintReport, _not_checked, render
from rpg_story_adjuster.model import COMMANDS, Walk

__all__ = ["lint", "render", "LintReport"]


def lint(files: dict, walk: Walk, only_file: str | None = None) -> LintReport:
    """Run every rule. `files` is {name: parsed JSON} and `walk` is the walk of the same files. With `only_file` the
    whole project is still analysed (an erase anywhere counts), but a picture is placed in that file."""
    lists = [cl for cl in walk.lists if cl.kind == COMMANDS]
    by_path = {(cl.file, cl.path): cl for cl in lists}
    common = _common_events(files, by_path)
    reach = _Reach(common)
    erases = _Erases(reach)
    findings: list = []
    findings.extend(_pictures_partly_erased(lists, erases))
    findings.extend(_pictures_never_erased(lists, erases, only_file))
    pages = _pages(files, by_path, reach)
    findings.extend(_autorun_never_ends(pages))
    findings.extend(_switch_left_on(pages))
    findings.extend(_music_not_restored(lists, reach))
    findings.sort(key=lambda f: (f.rule, f.file, tuple(str(step) for step in f.path)))
    return LintReport(tuple(findings), len(lists), _not_checked(lists))
