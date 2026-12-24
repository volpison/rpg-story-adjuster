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

    Worked out with an explicit stack, so a long chain of calls cannot overflow Python's stack, and once per list,
    so the work is the size of the project however the calls are nested. A common event that calls itself
    (directly or through others) is not followed a second time: the place of that call gets an "unknown" event
    (the same as a script that mentions the music), which ends the verdict for a list that is still open there."""

    def __init__(self, common: dict):
        self.common = common
        self._memo: dict = {}

    def _items(self, cl) -> list:
        """The commands of `cl` that matter: ("event", kind, record) and ("call", the called list, the record)."""
        items = []
        for record in cl.records:
            kind = _KIND.get(record.code)
            if kind is None and record.code in (SCRIPT, SCRIPT_MORE) and "bgm" in _script_text(record).lower():
                kind = _SCRIPT
            if kind == _LEAVE and record.indent:              # inside a branch: only some paths leave
                continue
            if kind is not None:
                items.append(("event", kind, record))
            elif record.code == COMMON_EVENT and record.params and type(record.params[0]) is int:
                called = self.common.get(record.params[0])
                if called is not None:
                    items.append(("call", called, record))
        return items

    @staticmethod
    def _add(out: list, events, in_branch: bool = False) -> None:
        """Put the events of a called list at the end of `out`: the same kind twice in a row counts once, and a list
        that grows past the limit is cut (one "script" event stands for "unknown": no verdict)."""
        for kind, _, record in events:
            if in_branch and kind == _LEAVE:                  # called from inside a branch: only some paths leave
                continue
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
        stack = [[key, self._items(cl), 0, [], False]]               # key, items, position, out, called in a branch
        while True:
            frame = stack[-1]
            ckey, items, position, out, _ = frame
            if position < len(items):
                frame[2] += 1
                what, kind, record = items[position]
                if what == "event":
                    if len(out) >= _LIMIT:                # too long: no verdict for this list
                        out[-1:] = [(_SCRIPT, True, record)]
                        frame[2] = len(items)
                    else:
                        out.append((kind, True, record))
                    continue
                called = kind
                called_key = (called.file, called.path)
                if called_key in self._memo:
                    self._add(out, self._memo[called_key], bool(record.indent))
                elif called_key in on_stack:              # a call loop: not followed again, the verdict ends here
                    self._add(out, ((_SCRIPT, True, record),))
                else:
                    on_stack.add(called_key)
                    stack.append([called_key, self._items(called), 0, [], bool(record.indent)])
                continue
            result = tuple(out)
            self._memo[ckey] = result
            on_stack.discard(ckey)
            stack.pop()
            if not stack:
                return result
            self._add(stack[-1][3], result, stack[-1][4])


def _music_not_restored(lists: list, reach: _Reach) -> list:
    """Each list is followed in the order it runs. Save BGM (in the list itself) opens an episode; Play BGM or
    Fadeout BGM changes the music; Replay BGM after the change closes it. A second Save BGM, in the list or in a
    common event it calls, keeps the changed music, so an episode that was changed and not restored by then is
    lost: it stays pending, and a later replay closes only the current episode.

    Left unjudged, for all pending episodes: a scene exit after the change (Transfer Player, Game Over, Return to
    Title: the next map or screen has its own music) that every path takes, that is, one that is not inside a
    branch of the list it is in (nor in a common event that is called from inside a branch), and a script line
    that mentions the music (it may replay it). A Replay BGM before the change does not close an episode, and one
    of an earlier episode does not count for a later one."""
    events = _Events(reach.common)
    out = []
    for cl in lists:
        pending: list = []                                    # episodes lost: [saved, changed, plugins]
        current = None                                        # the open episode: [saved, changed or None, plugins]
        for kind, own, record in events.of(cl):
            if kind == _SAVE:
                if current is not None and current[1] is not None:
                    pending.append(current)
                    current = None
                if own:
                    current = [record, None, 0]
            elif kind == _SCRIPT:
                pending.clear()
                current = None
            elif kind == _LEAVE:
                if current is not None and current[1] is not None:
                    current = None
                    pending.clear()
                elif pending:
                    pending.clear()
            elif kind == _PLUGIN:
                for episode in pending + ([current] if current else []):
                    episode[2] += 1
            elif current is None:
                continue
            elif kind == _CHANGE:
                if current[1] is None:
                    current[1] = (record, own)
            elif kind == _REPLAY:
                if current[1] is not None:
                    current = None
        if current is not None and current[1] is not None:
            pending.append(current)
        out.extend(_finding(cl, *episode) for episode in pending)
    return out


def _finding(cl, saved, changed, plugins: int) -> Finding:
    change, change_own = changed
    what = "plays other music" if change.code == PLAY_BGM else "fades the music out"
    where = f"command {change.index + 1}" if change_own else "in a common event it calls"
    text = (f"saves the music (command {saved.index + 1}) and then {what} ({where}), but nothing after that "
            "plays the saved music again. If the music is meant to come back, it does not.")
    if plugins:
        text += f" It has {plugins} plugin commands, which the tool cannot read and which may play it again."
    return Finding("music-not-restored", cl.file, cl.label, cl.path, text)
