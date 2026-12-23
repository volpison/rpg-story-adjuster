"""The "change ..." commands (125 to 128): gold, items, weapons and armors."""
from __future__ import annotations

from rpg_story_adjuster.forms.common import _is_int
from rpg_story_adjuster.forms.scan import _Scan


_CHANGE = {125: ("change gold", False, False), 126: ("change items", True, False),
           127: ("change weapons", True, True), 128: ("change armors", True, True)}


_CHANGE_OPS = ("+=", "-=")


def _say_change(code: int):
    prefix, has_id, has_equip = _CHANGE[code]
    size = 3 + has_id + has_equip

    def say(p):
        if not (isinstance(p, list) and len(p) == size):
            return None
        items = list(p)
        equip = items.pop() if has_equip else None
        ident = items.pop(0) if has_id else None
        op, kind, operand = items
        if not (all(_is_int(v) for v in items) and (not has_id or (_is_int(ident) and ident >= 0))
                and (not has_equip or type(equip) is bool) and 0 <= op < len(_CHANGE_OPS)):
            return None
        if kind == 1 and operand < 0:
            return None
        if kind not in (0, 1):
            return None
        parts = [prefix] + ([str(ident)] if has_id else []) + [_CHANGE_OPS[op],
                                                                f"variable {operand}" if kind == 1 else str(operand)]
        if has_equip:
            parts.append("include_equipment=" + ("true" if equip else "false"))
        return " ".join(parts)

    return say


def _unsay_change(code: int):
    prefix, has_id, has_equip = _CHANGE[code]

    def unsay(line: str):
        if not line.startswith(prefix + " "):
            return None
        try:
            s = _Scan(line).literal(prefix + " ")
            ident = [s.uint()] if has_id else []
            if has_id:
                s.literal(" ")
            op = s.value(dict(enumerate(_CHANGE_OPS)))
            s.literal(" ")
            if line.startswith("variable ", s.pos):
                kind, operand = 1, s.literal("variable ").uint()
            else:
                kind, operand = 0, s.integer()
            tail = [s.literal(" include_equipment=").boolean()] if has_equip else []
        except ValueError:
            return None
        return code, ident + [op, kind, operand] + tail, s.rest

    return unsay
