"""The patterns and small helpers that every friendly form uses."""
from __future__ import annotations

import json


_DECODER = json.JSONDecoder()


_NUMBER = r"(0|[1-9][0-9]*)"


_INT = r"(0|-?[1-9][0-9]*)"


_OPS = ("=", "+=", "-=", "*=", "/=", "%=")


def _is_int(v) -> bool:
    return type(v) is int


def _range(start: int, end: int) -> str:
    return str(start) if start == end else f"{start}..{end}"


_ON_OFF = {0: "ON", 1: "OFF"}
