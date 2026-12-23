"""The commands that are described by a table of fields (`declare`), and the one builder that reads and
writes them."""
from __future__ import annotations

from rpg_story_adjuster.forms.common import _ON_OFF, _is_int
from rpg_story_adjuster.forms.scan import _Scan, _word
from rpg_story_adjuster.textjson import dumps


_AUDIO_KEYS = ("name", "volume", "pitch", "pan")


def _field_ok(kind, value) -> bool:
    if kind == "uint":
        return _is_int(value) and value >= 0
    if kind == "int":
        return _is_int(value)
    if kind == "str":
        return type(value) is str
    if kind == "bool":
        return type(value) is bool
    if kind == "obj":
        return type(value) is dict
    if kind == "zero":
        return _is_int(value) and value == 0
    if kind == "color":
        return type(value) is list and len(value) == 4 and all(_is_int(v) for v in value)
    if kind == "audio":
        return (type(value) is dict and list(value) == list(_AUDIO_KEYS) and type(value["name"]) is str
                and all(_is_int(value[k]) for k in _AUDIO_KEYS[1:]))
    return _is_int(value)                                   # a words table: the word, or the number


def _field_text(kind, value) -> str:
    if kind in ("uint", "int"):
        return str(value)
    if kind == "str":
        return dumps(value)
    if kind == "bool":
        return "true" if value else "false"
    if kind == "obj":
        return dumps(value, compact=True)
    if kind == "color":
        return dumps(value)
    if kind == "audio":
        return f"{dumps(value['name'])} volume={value['volume']} pitch={value['pitch']} pan={value['pan']}"
    return _word(kind, value)


def _field_read(kind, s: "_Scan"):
    if kind == "uint":
        return s.uint()
    if kind == "int":
        return s.integer()
    if kind == "str":
        return s.json(str)
    if kind == "bool":
        return s.boolean()
    if kind == "obj":
        return s.json(dict)
    if kind == "color":
        value = s.json(list)
        if not _field_ok("color", value):
            raise ValueError("color")
        return value
    if kind == "audio":
        name = s.json(str)
        volume = s.literal(" volume=").integer()
        pitch = s.literal(" pitch=").integer()
        pan = s.literal(" pan=").integer()
        return {"name": name, "volume": volume, "pitch": pitch, "pan": pan}
    return s.value(kind)


def _form(code: int, prefix: str, fields: tuple):
    """`(say, unsay)` for a command written as `prefix` followed by its fields."""
    def say(p):
        if not (isinstance(p, list) and len(p) == len(fields)
                and all(_field_ok(kind, v) for (kind, _), v in zip(fields, p))):
            return None
        parts = [prefix]
        for (kind, name), value in zip(fields, p):
            if kind == "zero":
                continue
            parts.append((name + "=" if name else "") + _field_text(kind, value))
        return " ".join(parts)

    def unsay(line: str):
        if not line.startswith(prefix + " "):
            return None
        try:
            s = _Scan(line).literal(prefix)
            params = []
            for kind, name in fields:
                if kind == "zero":
                    params.append(0)
                    continue
                s.literal(" ")
                if name:
                    s.literal(name + "=")
                params.append(_field_read(kind, s))
        except ValueError:
            return None
        return code, params, s.rest

    return say, unsay


_ORIGIN = {0: "upper_left", 1: "center"}


_DESIGNATION = {0: "direct", 1: "variables"}


_BLEND = {0: "normal", 1: "additive", 2: "multiply", 3: "screen"}


_EASING = {0: "constant_speed", 1: "slow_start", 2: "slow_end", 3: "slow_start_and_end"}


_PICTURE_AT = (("int", "x"), ("int", "y"), ("int", "scale_x"), ("int", "scale_y"), ("int", "opacity"))


_DIRECTION = {0: "retain", 2: "down", 4: "left", 6: "right", 8: "up"}


_FADE = {0: "black", 1: "white", 2: "none"}


_ENABLE = {0: "enable", 1: "disable"}


_ITEM_TYPE = {1: "regular_item", 2: "key_item", 3: "hidden_item_a", 4: "hidden_item_b"}


_SCROLL = {2: "down", 4: "left", 6: "right", 8: "up"}


_PARTY = {0: "add", 1: "remove"}


_FORMS = {
    103: ("input number", (("uint", "variable"), ("uint", "digits"))),
    104: ("select item", (("uint", "variable"), (_ITEM_TYPE, "type"))),
    129: ("change party member", (("uint", "actor"), (_PARTY, "operation"), ("bool", "initialize"))),
    134: ("change save access", ((_ENABLE, None),)),
    135: ("change menu access", ((_ENABLE, None),)),
    136: ("change encounter", ((_ENABLE, None),)),
    137: ("change formation access", ((_ENABLE, None),)),
    203: ("set event location", (("int", "character"), ({0: "direct", 1: "variables", 2: "exchange"}, "designation"),
                                 ("int", "x"), ("int", "y"), (_DIRECTION, "direction"))),
    204: ("scroll map", ((_SCROLL, "direction"), ("uint", "distance"), ("uint", "speed"), ("bool", "wait"))),
    211: ("change transparency", ((_ON_OFF, None),)),
    233: ("rotate picture", (("uint", None), ("int", "speed"))),
    283: ("change battle background", (("str", "floor"), ("str", "wall"))),
    303: ("name input", (("uint", "actor"), ("uint", "max"))),
    320: ("change name", (("uint", "actor"), ("str", "name"))),
    322: ("change actor images", (("uint", "actor"), ("str", "character"), ("uint", "character_index"), ("str", "face"),
                                  ("uint", "face_index"), ("str", "battler"))),
    201: ("transfer player", ((_DESIGNATION, "designation"), ("int", "map"), ("int", "x"), ("int", "y"),
                              (_DIRECTION, "direction"), (_FADE, "fade"))),
    212: ("show animation", (("int", "character"), ("uint", "animation"), ("bool", "wait"))),
    213: ("show balloon", (("int", "character"), ("uint", "balloon"), ("bool", "wait"))),
    223: ("tint screen", (("color", None), ("uint", "duration"), ("bool", "wait"))),
    224: ("flash screen", (("color", None), ("uint", "duration"), ("bool", "wait"))),
    225: ("shake screen", (("int", "power"), ("int", "speed"), ("uint", "duration"), ("bool", "wait"))),
    231: ("show picture", (("uint", None), ("str", None), (_ORIGIN, "origin"), (_DESIGNATION, "designation"))
          + _PICTURE_AT + ((_BLEND, "blend"),)),
    232: ("move picture", (("uint", None), ("zero", None), (_ORIGIN, "origin"), (_DESIGNATION, "designation"))
          + _PICTURE_AT + ((_BLEND, "blend"), ("uint", "duration"), ("bool", "wait"), (_EASING, "easing"))),
    235: ("erase picture", (("uint", None),)),
    241: ("play bgm", (("audio", None),)),
    242: ("fade out bgm", (("uint", None),)),
    245: ("play bgs", (("audio", None),)),
    246: ("fade out bgs", (("uint", None),)),
    249: ("play me", (("audio", None),)),
    250: ("play se", (("audio", None),)),
    357: ("plugin command", (("str", None), ("str", None), ("str", None), ("obj", None))),
}


declare = _form          # for other modules that declare forms the same way (routes)


_FORM_PAIRS = {code: _form(code, prefix, fields) for code, (prefix, fields) in _FORMS.items()}
