"""The music rule: a list saves the music, changes it, and nothing plays the saved music again."""
from __future__ import annotations

from rpg_story_adjuster.lint.codes import (
    FADEOUT_BGM, GAME_OVER, PLAY_BGM, PLUGIN_COMMAND, REPLAY_BGM, RETURN_TO_TITLE, SAVE_BGM, SCRIPT, SCRIPT_MORE,
    TRANSFER_PLAYER)
from rpg_story_adjuster.lint.pictures import _Reach
from rpg_story_adjuster.lint.report import Finding
from rpg_story_adjuster.lint.scripts import _script_text

_LEAVES_THE_SCENE = (TRANSFER_PLAYER, GAME_OVER, RETURN_TO_TITLE)     # the next map or screen has its own music


def _music_not_restored(lists: list, reach: _Reach) -> list:
    """A list that has Save BGM and, after it, Play BGM or Fadeout BGM, with no Replay BGM after the save (in the
    list or in a common event it calls). Not judged: a list that leaves the scene after the change (a map has its
    own music), or that has a script line that mentions the music after the save (it may replay it)."""
    out = []
    for cl in lists:
        records = cl.records
        saved = next((i for i, r in enumerate(records) if r.code == SAVE_BGM), None)
        if saved is None:
            continue
        changed = next((i for i in range(saved + 1, len(records)) if records[i].code in (PLAY_BGM, FADEOUT_BGM)), None)
        if changed is None:
            continue
        if any(r.code in _LEAVES_THE_SCENE for r in records[changed + 1:]):
            continue
        # The reach lists the list's own records first, then those of the common events it calls: everything after
        # the save is what can run after it.
        after = reach.of(cl)[saved + 1:]
        if any(r.code == REPLAY_BGM for r in after):
            continue
        if any(r.code in (SCRIPT, SCRIPT_MORE) and "bgm" in _script_text(r).lower() for r in after):
            continue
        plugin = sum(1 for r in after if r.code == PLUGIN_COMMAND)
        what = "plays other music" if records[changed].code == PLAY_BGM else "fades the music out"
        text = (f"saves the music (command {records[saved].index + 1}) and then {what} (command "
                f"{records[changed].index + 1}), but nothing after that plays the saved music again. If the music "
                "is meant to come back, it does not.")
        if plugin:
            text += (f" It has {plugin} plugin commands, which the tool cannot read and which may play it "
                     "again.")
        out.append(Finding("music-not-restored", cl.file, cl.label, cl.path, text))
    return out
