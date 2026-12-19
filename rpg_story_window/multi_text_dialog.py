"""The editor for the text of several files at once (needs PySide6): one tab per file. It holds the texts and
hands them back; whether they can be applied is decided by `viewmodel.preview_texts_change` and the plan, never
here. Nothing is written until the person has seen the preview and applied it."""
from __future__ import annotations

import time
from collections.abc import Callable

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QTabWidget,
                               QVBoxLayout, QWidget)

from rpg_story_adjuster.project import ProjectError
from rpg_story_window.code_edit import CodeEdit
from rpg_story_window.find_bar import FindBar
from rpg_story_window.text_dialog import POLL_MS, ExternalHooks
from rpg_story_window.view_bar import ViewController

HELP = ("Each tab is the text of one file. Change the commands between \"page\" and \"end page\" (or \"common event\" "
        "and \"end common event\"); leave the lines that start with #! and the headings as they are. \"Preview "
        "changes…\" checks all the tabs together and shows what would be written; it writes nothing. A tab with a "
        "dot has been changed.")


class MultiTextDialog(QDialog):
    def __init__(self, texts, parent=None, view=None, on_view: Callable | None = None, current: dict | None = None,
                 external: ExternalHooks | None = None):
        super().__init__(parent)
        self.external, self.session = external, None
        self._error, self._waiting_text = False, ""
        self.files = [t.file for t in texts]
        self.original = {t.file: t.text for t in texts}              # what the files said: `changed` compares with it
        self.setWindowTitle("Edit the text of " + ", ".join(self.files))
        self.resize(940, 680)
        self.tabs = QTabWidget()
        self.editors = {}
        self.look = None
        for text in texts:
            editor = CodeEdit(view=view)
            editor.setPlainText((current or {}).get(text.file, text.text))    # `current`: what was typed so far
            self.editors[text.file] = editor
            self.tabs.addTab(editor, text.file)
            if self.look is None:
                self.look = ViewController(view, on_view, editor)      # one bar for every tab
            else:
                self.look.add_edit(editor)
            editor.textChanged.connect(self._mark_tabs)
        self.find = FindBar()                                    # Ctrl+F; looks in the tab that is showing
        self.find.set_edit(self.tabs.currentWidget())
        self.find.attach_to(self)
        self.tabs.currentChanged.connect(lambda _n: self.find.set_edit(self.tabs.currentWidget()))
        self.help = QLabel(HELP)
        self.help.setWordWrap(True)
        self.buttons = QDialogButtonBox()
        self.preview_button = self.buttons.addButton("Preview changes…", QDialogButtonBox.ButtonRole.AcceptRole)
        self.external_button = self.buttons.addButton("Edit in your own editor…", QDialogButtonBox.ButtonRole.ActionRole)
        self.external_button.setVisible(external is not None)
        self.close_button = self.buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        self.waiting = QLabel("")
        self.waiting.setWordWrap(True)
        self.load_button = QPushButton("Load the saved text now")
        self.stop_button = QPushButton("Stop editing in your own editor")
        self.banner = QWidget()
        banner_layout = QHBoxLayout(self.banner)
        banner_layout.setContentsMargins(0, 0, 0, 0)
        banner_layout.addWidget(self.waiting, 1)
        banner_layout.addWidget(self.load_button)
        banner_layout.addWidget(self.stop_button)
        self.banner.setVisible(False)
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._load_saved)
        self.external_button.clicked.connect(self.start_external)
        self.load_button.clicked.connect(self._load_saved)
        self.stop_button.clicked.connect(self.stop_external)
        layout = QVBoxLayout(self)
        layout.addWidget(self.help)
        if self.look is not None:
            layout.addWidget(self.look.bar)
        layout.addWidget(self.banner)
        layout.addWidget(self.tabs)
        layout.addWidget(self.find)
        layout.addWidget(self.buttons)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self._mark_tabs()                                        # a tab that comes back with typed text has its dot

    @property
    def edited(self) -> dict:
        """{file name: the text in its tab}, in the order of the tabs."""
        return {name: self.editors[name].toPlainText() for name in self.files}

    @property
    def changed(self) -> bool:
        return any(self.edited[name] != self.original[name] for name in self.files)

    def _mark_tabs(self) -> None:
        for number, name in enumerate(self.files):
            dirty = self.editors[name].toPlainText() != self.original[name]
            self.tabs.setTabText(number, name + (" \u2022" if dirty else ""))

    def confirm_discard(self) -> bool:                       # one place to replace in tests
        answer = QMessageBox.question(self, "Close without previewing?",
                                      "You changed the text. Close and lose your changes?")
        return answer == QMessageBox.StandardButton.Yes

    # -- the person's own editor ---------------------------------------------------------------------

    def start_external(self) -> None:
        """Write every tab to a scratch file, open them all in the chosen editor, and wait for them to be saved."""
        if self.external is None or self.session is not None:
            return
        editor = self.external.choose_editor()
        if not editor:
            return
        try:
            session = self.external.start(self.edited)
        except ProjectError as e:
            self.external.inform("Cannot edit in your own editor", str(e))
            return
        problem = self.external.launch(editor, session.paths)
        if problem:
            session.close()
            self.external.inform("Cannot start your editor", problem)
            return
        self.session = session
        for editor_widget in self.editors.values():
            editor_widget.setReadOnly(True)
        self.external_button.setEnabled(False)
        names = ", ".join(path.name for path in session.paths)
        self._waiting_text = (f"Your editor has {names}. Save them there and the text appears here; then use Preview "
                              "changes…. The tabs are read-only until you stop.")
        self._error = False
        self.waiting.setText(self._waiting_text)
        self.banner.setVisible(True)
        self._clock.start(POLL_MS)

    def _load_saved(self, final: bool = False) -> bool:
        """Take the texts the editor saved, for the files saved with something new. False when a saved file cannot be
        read (the sentence is in the banner); the files that could be read are taken all the same."""
        if self.session is None:
            return True
        changed, problem = self.session.poll(final)
        for name, text in changed.items():
            self.editors[name].setPlainText(text)
        if problem:
            self.waiting.setText(problem)
            self._error = True
            return False
        if changed:
            self.waiting.setText(f"Loaded {', '.join(changed)} saved in your editor at " + time.strftime("%H:%M:%S")
                                 + ". Save again to load again, or use Preview changes….")
        elif self._error:                                        # readable again
            self.waiting.setText(self._waiting_text)
        self._error = False
        return True

    def confirm_drop_saved(self) -> bool:
        """The last save of a file cannot be read; may the session end without it? One place to replace in tests."""
        answer = QMessageBox.question(self, "A saved file cannot be read",
                                      self.waiting.text() + "\n\nStop anyway? The tabs keep the text they have in this "
                                      "window, without what you saved last in that file.")
        return answer == QMessageBox.StandardButton.Yes

    def stop_external(self) -> bool:
        """Take what was saved last, end the session and give the texts back to the tabs. False (and the session
        stays) when a saved file cannot be read and the person does not want to go on without it."""
        if self.session is None:
            return True
        if not self._load_saved(final=True) and not self.confirm_drop_saved():
            return False
        self._end_session()
        return True

    def _end_session(self) -> None:
        self._clock.stop()
        if self.session is not None:
            self.session.close()
        self.session = None
        for editor_widget in self.editors.values():
            editor_widget.setReadOnly(False)
        self.external_button.setEnabled(True)
        self.banner.setVisible(False)

    def accept(self) -> None:
        if self.stop_external():                                 # a save just before the click is not lost
            super().accept()

    def reject(self) -> None:
        if self.session is not None and not self._load_saved(final=True) and not self.confirm_drop_saved():
            return                                               # a save just before closing counts as a change
        if not self.changed or self.confirm_discard():
            self._end_session()
            super().reject()
