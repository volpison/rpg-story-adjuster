"""A throwaway reader for what the printer writes, used only by the tests.

It rebuilds the records of one command list from its printed lines, so that a test can prove, before the real
parser exists, that `print` loses nothing: records -> text -> records gives the records back. It accepts only
the forms the printer writes and is not the phase 5 parser (which refuses bad input with a line and column,
accepts the documented freedoms, and reads whole files). It is kept short on purpose and is deleted when the
parser's own round-trip gate (R3) replaces it.
"""
from __future__ import annotations

import json

from rpg_story_adjuster import forms, routes, shops
from rpg_story_adjuster.commands import table

_DECODER = json.JSONDecoder()
_SECTIONS = {"else": 411, "when cancel": 403, "if win": 601, "if escape": 602, "if lose": 603}
_CLOSERS = {"end if": 412, "end loop": 413, "end choices": 404, "end battle": 604}
_CONTINUATION_CODES = frozenset(table.CONTINUATIONS.values())


class _Frame:
    def __init__(self, rule, params):
        self.rule, self.params = rule, params
        self.open_body = rule.head_body             # is there a body whose empty line is still to be written?
        self.answer = 0                             # the next "When [choice]" index


def read_commands(lines: list) -> list:
    """The records (dicts) of one printed command list (its lines, at any common indentation)."""
    lines = [line if line.lstrip(" ").startswith("|") is False else line.lstrip(" ") for line in lines]
    lines = [line.strip(" ") if not line.startswith("|") else line for line in lines]
    if lines and lines[0] == "raw list":
        return [_raw_list_record(line) for line in lines[1:-1]]
    out: list = []
    stack: list = []
    state = {"depth": 0, "head": None}

    def record(code, params, extras=(), at=None):
        d = {"code": code, "indent": state["depth"] if at is None else at, "parameters": params}
        d.update(extras)
        out.append(d)

    def empty_line():
        out.append({"code": 0, "indent": state["depth"], "parameters": []})

    def section(code, params, extras):
        frame = stack[-1]
        if frame.open_body:
            empty_line()
        state["depth"] -= 1
        record(code, params, extras)
        state["depth"] += 1
        frame.open_body = True

    def closer(code, params):
        frame = stack.pop()
        if frame.open_body:
            empty_line()
        state["depth"] -= 1
        record(code, params)

    route = None                                        # a movement route being read: [head, commands]
    shop = None                                         # a shop being read: [head, goods]
    for line in lines:
        if shop is not None:
            if line.strip() == shops.END:
                (purchase_only, rest), goods = shop
                params, conts = shops.build(purchase_only, goods)
                record(302, params, tuple(json.loads(rest[2:]).items()) if rest else ())
                for cont in conts:
                    record(605, cont)
                shop = None
            else:
                shop[1].append(shops.unsay_good(line.strip()))
                assert shop[1][-1] is not None, line
            continue
        if line.strip().startswith(shops.HEAD + " "):
            head = shops.unsay_head(line.strip())
            assert head is not None and (head[1] == "" or head[1].startswith(" @{")), line
            shop = (head, [])
            continue
        if route is not None:
            if line.strip() == routes.END:
                head, commands = route
                character, repeat, skippable, wait, list_last, rest = head
                params, conts = routes.build(character, repeat, skippable, wait, list_last, commands)
                record(205, params, tuple(json.loads(rest[2:]).items()) if rest else ())
                for cont in conts:
                    record(505, cont)
                route = None
            else:
                route[1].append(routes.unsay_command(line.strip()))
                assert route[1][-1] is not None, line
            continue
        if line.strip().startswith(routes.HEAD + " "):
            head = routes.unsay_head(line.strip())
            assert head is not None and (head[5] == "" or head[5].startswith(" @{")), line
            route = (head, [])
            continue
        if line.startswith("|"):
            stripped = line.rstrip(" ")
            assert len(stripped) >= 2 and stripped.endswith("|"), line
            if state.get("pending"):                        # the first line of a comment or script is its head's
                out[-1]["parameters"] = [stripped[1:-1]]
                state["pending"] = False
            else:
                record(table.CONTINUATIONS[state["head"]], [stripped[1:-1]])
            continue
        head = forms.unsay_text_head(line)
        if head is not None:
            code, rest = head
            assert rest == "" or rest.startswith(" @{"), line
            record(code, [None], tuple(json.loads(rest[2:]).items()) if rest else ())
            state["head"], state["pending"] = code, True
            continue
        word, _, rest = line.partition(" ")
        if word == "raw":
            code_text, _, rest = rest.partition(" ")
            code = int(code_text)
            params, extras = _params_and_extras(rest)
            rule = stack[-1].rule if stack else None
            if rule is not None and code == rule.closer:
                closer(code, params)
            elif rule is not None and code in {s.code for s in rule.sections}:
                if code == 402:
                    stack[-1].answer += 1           # a raw answer line still counts as an answer
                section(code, params, extras)
            elif code in _CONTINUATION_CODES:
                record(code, params, extras)
            else:
                record(code, params, extras)
                state["head"] = code
                new_rule = table.block_rule(code, params)
                if new_rule is not None:
                    stack.append(_Frame(new_rule, params))
                    state["depth"] += 1
            continue
        friendly = forms.unsay(line)
        if friendly is not None:
            code, params, rest = friendly
            assert rest == "" or rest.startswith(" @{"), line
            record(code, params, tuple(json.loads(rest[2:]).items()) if rest else ())
            state["head"] = code
            new_rule = table.block_rule(code, params)        # a friendly line may open a block (if ...)
            if new_rule is not None:
                stack.append(_Frame(new_rule, params))
                state["depth"] += 1
            continue
        text, extras = _split_extras(line)
        if text.startswith("when ") and text != "when cancel":
            frame = stack[-1]
            n = int(text[5:])
            assert n == frame.answer, line
            frame.answer += 1
            section(402, [n, frame.params[0][n]], extras)
        elif text in _SECTIONS:
            section(_SECTIONS[text], [], extras)
        elif text in _CLOSERS:
            closer(_CLOSERS[text], [])
        else:
            raise AssertionError(f"line not understood: {line!r}")
    assert not stack, "a block is not closed"
    empty_line()                                    # the end of the list
    return out


def _params_and_extras(text: str):
    params, end = _DECODER.raw_decode(text)
    rest = text[end:]
    if not rest:
        return params, ()
    assert rest.startswith(" @"), text
    return params, tuple(json.loads(rest[2:]).items())


def _split_extras(line: str):
    if " @{" in line:
        text, _, extras = line.partition(" @")
        return text, tuple(json.loads(extras).items())
    return line, ()


def _raw_list_record(line: str) -> dict:
    line = line.strip()
    head = line.split(" ", 2)
    if len(head) < 3 or not (head[0].isdigit() and head[1].lstrip("-").isdigit()):
        return json.loads(line)                         # a whole record as JSON (any value)
    code, indent, rest = head
    params, extras = _params_and_extras(rest)
    d = {"code": int(code), "indent": int(indent), "parameters": params}
    d.update(extras)
    return d
