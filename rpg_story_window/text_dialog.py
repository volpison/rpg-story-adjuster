"""The editor for the text of one page (needs PySide6). It holds the text and hands it back; whether the text
can be applied is decided by `viewmodel.preview_text_change` and the plan, never here. Nothing is written
until the person has seen the preview and applied it."""
from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QMessageBox, QPushButton,
                               QVBoxLayout, QWidget)

from rpg_story_adjuster.project import ProjectError
from rpg_story_window import editorstyle
from rpg_story_window.code_edit import CodeEdit

HELP = ("Change the commands between the \"page\" line and \"end page\" (see the user guide, \"Edit the text of a "
        "page\"). Leave the lines that start with #! and the headings as they are. \"Preview changes…\" shows what "
        "would be written and writes nothing; your text is checked there, and a mistake is shown with its line.")


POLL_MS = 500                                                # how often the scratch file is looked at while waiting


@dataclass
class ExternalHooks:
    """What the dialog needs to hand the text to the person's own editor; the window supplies it (and the tests
    replace it)."""
    choose_editor: Callable        # () -> the program to use (asking the first time), or None when cancelled
    start: Callable                # (text) -> external_editor.Session; raises ProjectError (sentence)
    launch: Callable               # (editor, file) -> "" when started, else a sentence
    inform: Callable               # (title, text) -> None


class TextEditDialog(QDialog):
    def __init__(self, title: str, text: str, parent=None, original: str | None = None,
                 external: ExternalHooks | None = None, theme: str = "auto", on_theme: Callable | None = None):
        super().__init__(parent)
        self.on_theme = on_theme
        self.external, self.session = external, None
        self._error, self._waiting_text = False, ""
        self.setWindowTitle("Edit the text of " + title)
        self.resize(900, 640)
        self.original = text if original is None else original      # what the page said: `changed` compares with it
        self.editor = CodeEdit(choice=theme)
        self.editor.setPlainText(text)
        self.theme_box = QComboBox()                                  # colours: follow the desktop, or light, or dark
        for choice, label in (("auto", "Colours: like the desktop"), ("light", "Colours: light"),
                              ("dark", "Colours: dark")):
            self.theme_box.addItem(label, choice)
        self.theme_box.setCurrentIndex(max(0, editorstyle.CHOICES.index(theme)) if theme in editorstyle.CHOICES else 0)
        self.theme_box.currentIndexChanged.connect(self._theme_picked)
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
        layout.addWidget(self.theme_box)
        layout.addWidget(self.banner)
        layout.addWidget(self.editor)
        layout.addWidget(self.buttons)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

    @property
    def edited(self) -> str:
        return self.editor.toPlainText()

    @property
    def changed(self) -> bool:
        return self.edited != self.original

    def confirm_discard(self) -> bool:                       # one place to replace in tests
        answer = QMessageBox.question(self, "Close without previewing?",
                                      "You changed the text. Close and lose your changes?")
        return answer == QMessageBox.StandardButton.Yes

    def _theme_picked(self) -> None:
        choice = self.theme_box.currentData()
        self.editor.set_theme_choice(choice)
        if self.on_theme is not None:
            self.on_theme(choice)                                     # the window remembers it

    # -- the person's own editor ---------------------------------------------------------------------

    def start_external(self) -> None:
        """Write the text to a scratch file, open it in the chosen editor, and wait for it to be saved."""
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
        problem = self.external.launch(editor, session.path)
        if problem:
            session.close()
            self.external.inform("Cannot start your editor", problem)
            return
        self.session = session
        self.editor.setReadOnly(True)
        self.external_button.setEnabled(False)
        self._waiting_text = (f"Your editor has {session.path.name}. Save it there and the text appears here; then "
                              "use Preview changes…. The text below is read-only until you stop.")
        self._error = False
        self.waiting.setText(self._waiting_text)
        self.banner.setVisible(True)
        self._clock.start(POLL_MS)

    def _load_saved(self, final: bool = False) -> bool:
        """Take the text the editor saved, when it saved something new. False when the saved file cannot be read
        (the sentence is in the banner)."""
        if self.session is None:
            return True
        try:
            text = self.session.poll(final)
        except ProjectError as e:
            self.waiting.setText(str(e))
            self._error = True
            return False
        if self._error and text is None:                         # readable again, and the same text as before
            self.waiting.setText(self._waiting_text)
        self._error = False
        if text is not None:
            self.editor.setPlainText(text)
            self.waiting.setText("Loaded the text saved in your editor at " + time.strftime("%H:%M:%S")
                                 + ". Save again to load again, or use Preview changes….")
        return True

    def confirm_drop_saved(self) -> bool:
        """The last save could not be read; may the session end without it? One place to replace in tests."""
        answer = QMessageBox.question(self, "The last save cannot be read",
                                      self.waiting.text() + "\n\nStop anyway? The text stays as it is in this window, "
                                      "without what you saved last.")
        return answer == QMessageBox.StandardButton.Yes

    def stop_external(self) -> bool:
        """Take what was saved last, end the session and give the text back to this editor. False (and the session
        stays) when the last save cannot be read and the person does not want to go on without it."""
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
        self.editor.setReadOnly(False)
        self.external_button.setEnabled(True)
        self.banner.setVisible(False)

    def accept(self) -> None:
        if self.stop_external():                              # a save just before the click is not lost
            super().accept()

    def reject(self) -> None:
        if self.session is not None and not self._load_saved(final=True) and not self.confirm_drop_saved():
            return                                            # a save just before closing counts as a change
        if not self.changed or self.confirm_discard():
            self._end_session()
            super().reject()
