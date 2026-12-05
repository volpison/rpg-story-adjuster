"""A fingerprint of the event logic of one data file. Pure.

`print` writes it into the text (the `#! base` line) and `apply-text` recomputes it from the project: if the two
differ, the text was printed from event logic that has changed since, and applying it would silently undo that
change. The fingerprint covers exactly what the text can edit, the command lists, and nothing else: moving a
tile in the editor changes the file but not its fingerprint; changing a command, or renumbering a switch with
`apply`, does."""
from __future__ import annotations

import hashlib
import json

from rpg_story_adjuster.model import COMMANDS
from rpg_story_adjuster.walker import walk_file

PREFIX = "sha256:"


def lists_fingerprint(name: str, value) -> str | None:
    """`sha256:<hex>` over every command list of the file (its place and its JSON, in file order), or None when
    a list cannot be written as JSON at all (the text is then printed without a base and cannot be applied)."""
    digest = hashlib.sha256()
    try:
        for cl in walk_file(name, value).lists:
            if cl.kind != COMMANDS:
                continue
            found = value
            for step in cl.path:
                found = found[step]
            digest.update(_dumps(list(cl.path)) + b"\0" + _dumps(found) + b"\n")
    except (TypeError, ValueError, RecursionError):
        return None
    return PREFIX + digest.hexdigest()


def _dumps(value) -> bytes:
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True, allow_nan=True).encode("ascii")
