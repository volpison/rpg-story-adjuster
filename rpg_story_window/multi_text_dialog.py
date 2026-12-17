"""The editor for the text of several files at once (needs PySide6): one tab per file. It holds the texts and
hands them back; whether they can be applied is decided by `viewmodel.preview_texts_change` and the plan, never
here. Nothing is written until the person has seen the preview and applied it."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QMessageBox, QTabWidget, QVBoxLayout

from rpg_story_window.code_edit import CodeEdit
from rpg_story_window.view_bar import ViewController

HELP = ("Each tab is the text of one file. Change the commands between \"page\" and \"end page\" (or \"common event\" "
        "and \"end common event\"); leave the lines that start with #! and the headings as they are. \"Preview "
        "changes…\" checks all the tabs together and shows what would be written; it writes nothing. A tab with a "
        "dot has been changed.")


class MultiTextDialog(QDialog):
    def __init__(self, texts, parent=None, view=None, on_view: Callable | None = None, current: dict | None = None):
        super().__init__(parent)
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
        self.help = QLabel(HELP)
        self.help.setWordWrap(True)
        self.buttons = QDialogButtonBox()
        self.preview_button = self.buttons.addButton("Preview changes…", QDialogButtonBox.ButtonRole.AcceptRole)
        self.close_button = self.buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        layout = QVBoxLayout(self)
        layout.addWidget(self.help)
        if self.look is not None:
            layout.addWidget(self.look.bar)
        layout.addWidget(self.tabs)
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

    def reject(self) -> None:
        if not self.changed or self.confirm_discard():
            super().reject()
