"""What the steps of the smoke test share: the step recorder, the results, small helpers and the context.

Needs PySide6 only inside the helpers that touch Qt. `APP` is the one QApplication; `smoke_test_qt.main` sets it."""
from __future__ import annotations

import time
import traceback

RESULTS: list = []
APP = None


class Context:
    """The things every step may need, set by `smoke_test_qt.main` before the steps run: `win` (the window),
    `args`, `popups` (the message boxes that would have blocked), `tmp` (a temp folder), `folder` (the project),
    `viewmodel`, `project_data` / `write_project` (the test project's builder; None on your own project),
    `snapshot_of`, `snapshot` and `untouched` (the bytes of every file, to prove nothing was written)."""
    def __init__(self, **things):
        self.__dict__.update(things)


class step:
    """`with step("name") as s:` records PASS/FAIL and seconds, and keeps going after a failure."""
    def __init__(self, name):
        self.name, self.note = name, ""

    def __enter__(self):
        self.t = time.monotonic()
        print(f"... {self.name}", flush=True)
        return self

    def __exit__(self, et, ev, tb):
        dt = time.monotonic() - self.t
        note = self.note
        if et is not None:
            print("".join(traceback.format_exception(et, ev, tb)), flush=True)
            note = "".join(traceback.format_exception(et, ev, tb)).strip().splitlines()[-1]
        RESULTS.append((self.name, et is None, dt, note))
        print(f"    {'PASS' if et is None else 'FAIL'}  {dt:.2f}s  {note}", flush=True)
        return True


def pump(n=20):
    for _ in range(n):
        APP.processEvents()


def walk_items(item):
    for i in range(item.childCount()):
        child = item.child(i)
        yield child
        yield from walk_items(child)


def marked_lines(edit):
    return [s.cursor.blockNumber() for s in edit.extraSelections()]


def undo_newest(win) -> None:
    """What the person does to undo the last change: Edit, Undo and backups, then the button of the list."""
    from PySide6.QtWidgets import QDialog
    ask = win._run_dialog
    win._run_dialog = lambda dialog: (dialog.put_back_button.click(), dialog.result() == QDialog.DialogCode.Accepted)[1]
    try:
        win.undo_and_backups()
    finally:
        win._run_dialog = ask
