"""Run slow work off the screen thread and say what it is doing (needs PySide6).

`run_with_progress(parent, title, work)` calls `work(progress)` in a worker thread and returns what it returns (or
raises what it raised). `progress(text, done, total)` is the callback the core calls ("Writing Map012.json", 3, 20);
it only sends the words to the window, it decides nothing. A short job never shows a dialog; a long one shows one
that names the step and the file, with a bar and the seconds so far. While it runs the window's panes and menus are switched off,
so nothing else can be started; the dialog has no Cancel button because stopping half-way through writing files is
what the backup and rollback exist to repair, not something to offer."""
from __future__ import annotations

import time

from PySide6.QtCore import QEventLoop, QThread, QTimer, Signal
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QVBoxLayout

from rpg_story_window import viewmodel

SHOW_AFTER_MS = 400                      # a job faster than this never flashes a dialog
_MIN_GAP = 0.05                          # seconds between two counted messages; the last of a series always goes


READING_NOTE = "Please wait. Nothing in your project is changed."
WRITING_NOTE = ("Please wait. Do not close this program or RPG Maker MZ's project meanwhile; "
                "your files are backed up first.")


class _Job(QThread):
    reported = Signal(str, int, int)     # text, done, total (-1: not known)

    def __init__(self, work):
        super().__init__()
        self.work, self.result, self.error, self._last = work, None, None, 0.0

    def run(self):
        try:
            self.result = self.work(self._report)
        except BaseException as e:       # handed to the screen thread, which raises it there
            self.error = e

    def _report(self, text, done=None, total=None):
        now = time.monotonic()
        if done is not None and total and done != total and now - self._last < _MIN_GAP:
            return                       # a flood of "Reading ..." lines need not all be drawn
        self._last = now
        self.reported.emit(text, -1 if done is None else done, -1 if total is None else total)


class ProgressDialog(QDialog):
    def __init__(self, title: str, parent=None, writes: bool = False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(480)
        self._started, self.running = time.monotonic(), True
        self.step = QLabel(title + "…")
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)                          # busy until a count is known
        self.elapsed = QLabel("")
        self.note = QLabel(WRITING_NOTE if writes else READING_NOTE)
        self.note.setWordWrap(True)
        layout = QVBoxLayout(self)
        for widget in (self.step, self.bar, self.elapsed, self.note):
            layout.addWidget(widget)
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick)
        self._clock.start(500)

    def show_step(self, text: str, done: int, total: int) -> None:
        self.step.setText(viewmodel.describe_progress(text, None if done < 0 else done, None if total < 0 else total))
        if total > 0 and done >= 0:
            self.bar.setRange(0, total)
            self.bar.setValue(done)
        else:
            self.bar.setRange(0, 0)

    def _tick(self) -> None:
        self.elapsed.setText(f"{int(time.monotonic() - self._started)} s")

    def dispose(self) -> None:
        """Hide it, stop its clock and let Qt delete it: one dialog per job, none left behind."""
        self._clock.stop()
        self.close()
        self.deleteLater()

    def reject(self) -> None:            # Esc does not stop a job
        if not self.running:
            super().reject()

    def closeEvent(self, event) -> None:
        if self.running:
            event.ignore()
        else:
            super().closeEvent(event)


def _switch_off(window) -> list:
    """Switch off what the person could click (the pane area and the menus), not the window itself: the dialog is
    its child and would be greyed with it. Returns what was switched off."""
    widgets = []
    if window is not None:
        widgets = [w for w in (window.centralWidget(), window.menuBar()) if w is not None and w.isEnabled()]
    for widget in widgets:
        widget.setEnabled(False)
    return widgets


def run_with_progress(parent, title: str, work, writes: bool = False):
    """`writes=True` for a job that changes files (Apply, Undo): the dialog then says so."""
    job = _Job(work)
    dialog = ProgressDialog(title, parent, writes)
    loop = QEventLoop()
    job.finished.connect(loop.quit)
    job.reported.connect(dialog.show_step)
    show = QTimer()
    show.setSingleShot(True)
    show.timeout.connect(dialog.show)
    switched = _switch_off(parent)
    try:
        show.start(SHOW_AFTER_MS)
        job.start()
        loop.exec()
        job.wait()
    finally:
        show.stop()
        dialog.running = False
        dialog.dispose()
        for widget in switched:
            widget.setEnabled(True)
    if job.error is not None:
        raise job.error
    return job.result
