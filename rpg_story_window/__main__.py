"""Start the window: `python -m rpg_story_window [PROJECT]`. Needs PySide6 (`pip install PySide6`)."""
from __future__ import annotations

import sys


def main(argv: list | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        print("The window needs PySide6, which is not installed here. Install it with:  pip install PySide6\n"
              "The command line (python -m rpg_story_adjuster ...) works without it.", file=sys.stderr)
        return 2
    from rpg_story_window.window import MainWindow

    app = QApplication([sys.argv[0]])
    app.setApplicationName("RPG Story Adjuster")
    window = MainWindow()
    window.show()
    if argv:
        window.open_project(argv[0])
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
