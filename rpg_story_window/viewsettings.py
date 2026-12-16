"""How the window shows text: colours, font, line wrapping, line numbers (pure: no Qt). One `View` is shared by the
panes and the dialogs; the settings file keeps it between runs (`settings.py`)."""
from __future__ import annotations

from dataclasses import dataclass, replace

from rpg_story_window import editorstyle, settings

MIN_SIZE, MAX_SIZE, STEP = 6, 40, 1
KEYS = ("theme", "font_family", "font_size", "wrap", "numbers")


@dataclass(frozen=True)
class View:
    theme: str = "auto"            # "auto" (like the desktop), "light" or "dark"
    font_family: str = ""          # "" is the system's monospaced font
    font_size: int = 0             # points; 0 is the system's size for it
    wrap: bool = False             # wrap long lines instead of scrolling sideways
    numbers: bool = False          # line numbers beside the text

    def changed(self, **values) -> "View":
        """A copy with some fields replaced, every one checked (a bad value keeps the old one)."""
        clean = {k: v for k, v in ((k, _checked(k, v)) for k, v in values.items() if k in KEYS) if v is not None}
        return replace(self, **clean)


def clamp_size(size) -> int:
    """A usable point size: 0 stays 0 (the system's), anything else is held between the least and the most. Anything
    that is not a number (or is infinite) is 0."""
    try:
        size = int(size)
    except (TypeError, ValueError, OverflowError):
        return 0
    return 0 if size <= 0 else max(MIN_SIZE, min(MAX_SIZE, size))


def zoomed(size: int, delta: int, default: int) -> int:
    """The size after `delta` steps of zooming from `size` (`default` stands in for 0, the system's size)."""
    return clamp_size((size or default) + delta * STEP)


def _checked(key: str, value):
    """The value if it is right for the key, else None."""
    if key == "theme":
        return value if value in editorstyle.CHOICES else None
    if key == "font_family":
        return value.strip() if isinstance(value, str) else None
    if key == "font_size":
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        if value != value or value < 0 or value == float("inf"):          # nan, negative and infinite are bad values
            return None
        return clamp_size(value)
    if key in ("wrap", "numbers"):
        return value if isinstance(value, bool) else None
    return None


def load() -> View:
    """The remembered view; anything missing or wrong is the default."""
    stored = settings.load()
    return View().changed(theme=stored.get("editor_theme"), font_family=stored.get("font_family"),
                          font_size=stored.get("font_size"), wrap=stored.get("wrap"), numbers=stored.get("numbers"))


_FILE_KEY = {"theme": "editor_theme", "font_family": "font_family", "font_size": "font_size", "wrap": "wrap",
             "numbers": "numbers"}


def remember(before: View, after: View) -> bool:
    """Write what differs between two views; False when the settings could not be written."""
    values = settings.load()
    for key in KEYS:
        if getattr(before, key) != getattr(after, key):
            values[_FILE_KEY[key]] = getattr(after, key)
    return settings.save(values)
