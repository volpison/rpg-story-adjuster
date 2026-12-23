"""The music rule: a list saves the music, changes it, and nothing plays the saved music again."""
from __future__ import annotations

from rpg_story_adjuster.lint.codes import (
    COMMON_EVENT, FADEOUT_BGM, GAME_OVER, PLAY_BGM, PLUGIN_COMMAND, REPLAY_BGM, RETURN_TO_TITLE, SAVE_BGM, SCRIPT,
    SCRIPT_MORE, TRANSFER_PLAYER)
from rpg_story_adjuster.lint.pictures import _Reach
from rpg_story_adjuster.lint.report import Finding
from rpg_story_adjuster.lint.scripts import _script_text

_SAVE, _CHANGE, _REPLAY, _LEAVE, _SCRIPT, _PLUGIN = "save", "change", "replay", "leave", "script", "plugin"
_LIMIT = 5000                    # events kept for one list; if there are more, the rule gives no verdict for it
_REPEATS = (_REPLAY, _LEAVE, _SCRIPT, _CHANGE)   # the same kind twice in a row, from called lists, is one
_KIND = {SAVE_BGM: _SAVE, PLAY_BGM: _CHANGE, FADEOUT_BGM: _CHANGE, REPLAY_BGM: _REPLAY, TRANSFER_PLAYER: _LEAVE,
         GAME_OVER: _LEAVE, RETURN_TO_TITLE: _LEAVE, PLUGIN_COMMAND: _PLUGIN}


class _Events:
    """What a list does to the music, in the order it runs: its own commands, with each common event it calls put
    in at the place of the call (a call that comes later runs later). Only the commands that matter are kept,
    as `(kind, own, record)`; `own` is False for a command of a called common event.

    Worked out with an explicit stack, so a long chain of calls cannot overflow Python's stack. A common event
    that calls itself (directly or through others) is cut at the second visit, so the walk always ends. The
    result of each list is kept, except one that was cut by such a loop."""

    def __init__(self, common: dict):
        self.common = common
        self._memo: dict = {}
        self._cuts = 0                                    # how many times a call loop was cut so far

    def _items(self, cl) -> list:
        """The commands of `cl` that matter: ("event", kind, record) and ("call", the common event's list)."""
        items = []
        for record in cl.records:
            kind = _KIND.get(record.code)
            if kind is None and record.code in (SCRIPT, SCRIPT_MORE) and "bgm" in _script_text(record).lower():
                kind = _SCRIPT
            if kind is not None:
                items.append(("event", kind, record))
            elif record.code == COMMON_EVENT and record.params and type(record.params[0]) is int:
                called = self.common.get(record.params[0])
                if called is not None:
                    items.append(("call", called, None))
        return items

    @staticmethod
    def _add(out: list, events) -> None:
        """Put the events of a called list at the end of `out`: the same kind twice in a row counts once, and a list
        that grows past the limit is cut (one "script" event stands for "unknown": no verdict)."""
        for kind, _, record in events:
            if kind in _REPEATS and out and out[-1][0] == kind and not out[-1][1]:
                continue
            if len(out) >= _LIMIT:
                out[-1:] = [(_SCRIPT, False, record)]
                return
            out.append((kind, False, record))

    def of(self, cl) -> tuple:
        key = (cl.file, cl.path)
        if key in self._memo:
            return self._memo[key]
        on_stack = {key}
        stack = [[cl, key, self._items(cl), 0, [], self._cuts]]      # list, key, items, position, out, cuts at start
        while True:
            frame = stack[-1]
            current, ckey, items, position, out, cuts = frame
            if position < len(items):
                frame[3] += 1
                what, kind, record = items[position]
                if what == "event":
                    out.append((kind, True, record))
                    continue
                called = kind
                called_key = (called.file, called.path)
                if called_key in self._memo:
                    self._add(out, self._memo[called_key])
                elif called_key in on_stack:
                    self._cuts += 1
                else:
                    on_stack.add(called_key)
                    stack.append([called, called_key, self._items(called), 0, [], self._cuts])
                continue
            result = tuple(out)
            if self._cuts == cuts:                        # a result cut by a call loop is not kept for others
                self._memo[ckey] = result
            on_stack.discard(ckey)
            stack.pop()
            if not stack:
                return result
            self._add(stack[-1][4], result)


def _music_not_restored(lists: list, reach: _Reach) -> list:
    """Each list is followed in the order it runs. Save BGM (in the list itself) opens an episode; Play BGM or
    Fadeout BGM changes the music; Replay BGM after the change closes it. Left unjudged: an episode that goes on to
    leave the scene after the change (Transfer Player, Game Over, Return to Title: the next map or screen has its
    own music), and one where a script line mentions the music after the save (it may replay it). A Replay BGM
    that comes before the change does not close the episode, and one from an earlier episode does not count for a
    later one. A second Save BGM starts a new episode."""
    events = _Events(reach.common)
    out = []
    for cl in lists:
        saved = changed = None
        plugins = 0
        for kind, own, record in events.of(cl):
            if kind == _SAVE:
                if own:
                    saved, changed, plugins = record, None, 0
            elif saved is None:
                continue
            elif kind == _CHANGE:
                if changed is None:
                    changed = (record, own)
            elif kind == _REPLAY:
                if changed is not None:
                    saved = changed = None
            elif kind == _LEAVE:
                if changed is not None:
                    saved = changed = None
            elif kind == _SCRIPT:
                saved = changed = None
            elif kind == _PLUGIN:
                plugins += 1
        if saved is None or changed is None:
            continue
        change, change_own = changed
        what = "plays other music" if change.code == PLAY_BGM else "fades the music out"
        where = f"command {change.index + 1}" if change_own else "in a common event it calls"
        text = (f"saves the music (command {saved.index + 1}) and then {what} ({where}), but nothing after that "
                "plays the saved music again. If the music is meant to come back, it does not.")
        if plugins:
            text += f" It has {plugins} plugin commands, which the tool cannot read and which may play it again."
        out.append(Finding("music-not-restored", cl.file, cl.label, cl.path, text))
    return out
