"""What a change gives back, and the words every part uses to say which files it touched."""
from __future__ import annotations

from __future__ import annotations

from dataclasses import dataclass




@dataclass(frozen=True)
class Outcome:
    ok: bool
    lines: tuple                             # plain sentences to show


_BACKUP_TROUBLE = ("The backups of this project could not be used: {error}. Check that you may write in the game "
                   "folder and that no other program is holding it open, then try again.")


SHOWN_FILES = 3                              # file names written out in a sentence before "and N more"


def short_files(files, shown: int = SHOWN_FILES) -> str:
    """File names for a sentence: all of them when there are few, else the first ones and how many more
    ("A.json, B.json, C.json and 99 more")."""
    names = [str(f) for f in files]
    if len(names) <= shown + 1:                  # "and 1 more" would say no more than the name itself
        return ", ".join(names)
    return f"{', '.join(names[:shown])} and {len(names) - shown} more"
