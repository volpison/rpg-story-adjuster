"""The two picture rules, and the walk through the common events a list calls."""
from __future__ import annotations

from rpg_story_adjuster.lint.codes import COMMON_EVENT, ERASE_PICTURE, SCRIPT, SCRIPT_MORE, SHOW_PICTURE
from rpg_story_adjuster.lint.report import Finding
from rpg_story_adjuster.lint.scripts import _script_erases
from rpg_story_adjuster.model import CommandList


def _common_events(files: dict, by_path: dict) -> dict:
    """{common event id: its command list}, for the lists the walker could read."""
    out: dict = {}
    data = files.get("CommonEvents.json")
    if isinstance(data, list):
        for position, entry in enumerate(data):
            if isinstance(entry, dict):
                cl = by_path.get(("CommonEvents.json", (position, "list")))
                if cl is not None:
                    out[position] = cl
    return out


class _Reach:
    """What a list can do: its own records and those of every common event it calls, however deep.

    Worked out with an explicit stack and a visited set, so a long chain of calls cannot overflow the stack, a
    common event that calls itself ends, and a common event reached by many paths is read once per list. The
    result for each list is kept, so that the rules ask for it again without walking again."""

    def __init__(self, common: dict):
        self.common = common
        self._memo: dict = {}

    def of(self, cl: CommandList) -> tuple:
        key = (cl.file, cl.path)
        if key not in self._memo:
            out: list = []
            seen = {key}
            todo = [cl]
            while todo:
                current = todo.pop()
                for record in current.records:
                    out.append(record)
                    if record.code == COMMON_EVENT and record.params and type(record.params[0]) is int:
                        called = self.common.get(record.params[0])
                        if called is not None and (called.file, called.path) not in seen:
                            seen.add((called.file, called.path))
                            todo.append(called)
            self._memo[key] = tuple(out)
        return self._memo[key]


class _Erases:
    """Which picture numbers a list erases, counting the common events it calls."""

    def __init__(self, reach: _Reach):
        self.reach = reach
        self._memo: dict = {}

    def of(self, cl: CommandList) -> frozenset:
        key = (cl.file, cl.path)
        if key not in self._memo:
            numbers: set = set()
            for record in self.reach.of(cl):
                if record.code == ERASE_PICTURE and record.params and type(record.params[0]) is int:
                    numbers.add(record.params[0])
                elif record.code in (SCRIPT, SCRIPT_MORE):
                    numbers |= _script_erases(record)
            self._memo[key] = frozenset(numbers)
        return self._memo[key]


def _shown(cl: CommandList) -> dict:
    """{picture number: the first Show Picture record} for one list."""
    out: dict = {}
    for record in cl.records:
        if record.code == SHOW_PICTURE and record.params and type(record.params[0]) is int:
            out.setdefault(record.params[0], record)
    return out


def _numbers(items) -> str:
    return ", ".join(str(n) for n in sorted(items))


def _ends_with_erase(cl: CommandList) -> bool:
    """Is the last picture command of the list an Erase Picture (or a call that may clear)? A list that ends by
    showing pictures is a setup, and not having erased them is its job."""
    for record in reversed(cl.records):
        if record.code == ERASE_PICTURE or (record.code in (SCRIPT, SCRIPT_MORE) and _script_erases(record)):
            return True
        if record.code == SHOW_PICTURE:
            return False
        if record.code == COMMON_EVENT:
            return True                          # a call at the end may be the cleanup: do not judge
    return False


def _pictures_partly_erased(lists: list, erases: _Erases) -> list:
    out = []
    for cl in lists:
        shown = _shown(cl)
        if len(shown) < 2:
            continue
        erased = erases.of(cl)
        done = sorted(set(shown) & erased)
        left = sorted(set(shown) - erased)
        if done and left and len(left) <= len(done) and _ends_with_erase(cl):
            first = shown[left[0]]
            out.append(Finding(
                "pictures-partly-erased", cl.file, cl.label, cl.path,
                f"shows pictures {_numbers(shown)} and erases {_numbers(done)}, but nothing erases "
                f"{_numbers(left)} (picture {left[0]} is first shown at command {first.index + 1}). "
                "If this list is meant to clear the screen, it stops short."))
    return out


def _pictures_never_erased(lists: list, erases: _Erases, only_file: str | None = None) -> list:
    shown_at: dict = {}                         # picture number -> (list, record) of the first Show Picture
    erased_anywhere: set = set()
    for cl in lists:
        if only_file is None or cl.file == only_file:
            for number, record in _shown(cl).items():
                shown_at.setdefault(number, (cl, record))
        erased_anywhere |= erases.of(cl)
    out = []
    for number in sorted(set(shown_at) - erased_anywhere):
        cl, record = shown_at[number]
        out.append(Finding(
            "picture-never-erased", cl.file, cl.label, cl.path,
            f"picture {number} is shown (first at command {record.index + 1}) and no command in the project "
            "erases it, so it stays on the screen once it is shown."))
    return out
