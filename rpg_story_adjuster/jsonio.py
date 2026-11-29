"""The boundary: reading a game's JSON file and writing it back safely.

The only module that touches the disk for patching. It reads bytes, hands them to `patch.patch_ints`, and writes
the result through a temporary file (created exclusively) in the same folder, so a crash or a locked file never leaves half a file.
Backup, signature check and rollback belong to `apply` (a later change); this module only writes one file well.
"""
from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path
from typing import Sequence

from rpg_story_adjuster.patch import IntPatch, patch_ints

TMP_SUFFIX = ".rpgadj.tmp"       # the temporary file is "<name>.<random>.rpgadj.tmp" in the same folder


class WriteError(OSError):
    """The file could not be written. The file on disk is as it was. The text is meant for the user."""


def read_bytes(path: Path) -> bytes:
    return Path(path).read_bytes()


def write_atomic(path: Path, data: bytes) -> None:
    """Replace `path` with `data` through a temporary file next to it. On failure the original is untouched."""
    path = Path(path)
    tmp = None
    try:
        # mkstemp creates the file exclusively, so a link someone left at a fixed name is never opened
        fd, name = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=TMP_SUFFIX)
        tmp = Path(name)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            shutil.copymode(path, tmp)                      # a failure here stops the write: never widen access
        else:
            tmp.chmod(0o644)                                # mkstemp makes it private; a new file gets the usual mode
        os.replace(tmp, path)
    except OSError as e:
        if tmp is not None:
            try:
                tmp.unlink()
            except OSError:
                pass
        raise WriteError(f"{path.name} could not be written ({e.strerror or e}). It was not changed. "
                         "Close the game and the RPG Maker editor if they have it open, then try again.") from e


def patch_file(path: Path, patches: Sequence[IntPatch]) -> bool:
    """Apply the patches to the file. Returns False (and writes nothing) when there is nothing to change."""
    raw = read_bytes(path)
    patched = patch_ints(raw, patches)
    if patched == raw:
        return False
    write_atomic(path, patched)
    return True
