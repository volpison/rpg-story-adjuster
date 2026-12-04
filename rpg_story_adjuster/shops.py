"""Shop Processing (302) as text, in both directions. Pure.

The command holds the first item for sale and "purchase only"; the editor keeps every further item in a
continuation (605), each as `[type, id, price type, price]`. The text lists all items in one block:

    shop purchase_only=false
      item 41
      weapon 3 price=500
      armor 4 price=0
    end shop

An item line is `item|weapon|armor ID` for the standard price, or with `price=N` for a price of its own
(a price type of 1). `say_shop` returns lines only if `build` rebuilds exactly the parameters and the
continuation it was given; anything else (a type outside the three, a standard price that is not 0, a
negative number, other shapes) leaves the command and its lines `raw`.
"""

from __future__ import annotations

import re

from .patch import same_json

HEAD = "shop"
END = "end shop"

_TYPES = {0: "item", 1: "weapon", 2: "armor"}
_BY_WORD = {word: code for code, word in _TYPES.items()}
_NUMBER = r"(0|[1-9][0-9]*)"
_GOOD = re.compile(rf"(item|weapon|armor) {_NUMBER}(?: price={_NUMBER})?")
_HEAD = re.compile(rf"{HEAD} purchase_only=(true|false)")


def _is_int(v) -> bool:
    return type(v) is int


def say_good(good):
    """The line of one item for sale `[type, id, price type, price]`, or None if no line says it exactly."""
    if not (isinstance(good, list) and len(good) == 4 and all(_is_int(v) for v in good)):
        return None
    kind, ident, price_type, price = good
    if kind not in _TYPES or ident < 0:
        return None
    if price_type == 0 and price == 0:
        return f"{_TYPES[kind]} {ident}"
    if price_type == 1 and price >= 0:
        return f"{_TYPES[kind]} {ident} price={price}"
    return None


def unsay_good(line: str):
    """`[type, id, price type, price]` for an item line, or None."""
    m = _GOOD.fullmatch(line)
    if not m:
        return None
    price = m.group(3)
    return [_BY_WORD[m.group(1)], int(m.group(2)), 0 if price is None else 1, 0 if price is None else int(price)]


def unsay_head(line: str):
    """`(purchase_only, rest)` for a head line; `rest` is what follows (the extras)."""
    m = _HEAD.match(line)
    return (m.group(1) == "true", line[m.end():]) if m else None


def build(purchase_only: bool, goods: list):
    """The parameters and the continuation (605) parameters of a shop that sells these items (at least one)."""
    return [*goods[0], purchase_only], [list(good) for good in goods[1:]]


def say_shop(parameters, continuation):
    """The lines (head, one per item, `end shop`) or None if they would not rebuild exactly."""
    if not (isinstance(parameters, list) and len(parameters) == 5 and type(parameters[4]) is bool):
        return None
    goods = [parameters[:4], *continuation]
    lines = [say_good(g) for g in goods]
    if any(line is None for line in lines):
        return None
    lines = [f"{HEAD} purchase_only={'true' if parameters[4] else 'false'}", *lines, END]
    rebuilt = _rebuilt(lines)
    if rebuilt is None or not same_json(rebuilt[0], parameters) or not same_json(rebuilt[1], list(continuation)):
        return None
    return lines


def _rebuilt(lines):
    head = unsay_head(lines[0])
    if head is None or head[1] != "" or lines[-1] != END or len(lines) < 3:
        return None
    goods = [unsay_good(line) for line in lines[1:-1]]
    if any(g is None for g in goods):
        return None
    return build(head[0], goods)
