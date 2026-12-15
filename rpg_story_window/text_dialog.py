"""The editor for the text of one page (needs PySide6). It holds the text and hands it back; whether the text
can be applied is decided by `viewmodel.preview_text_change` and the plan, never here. Nothing is written
until the person has seen the preview and applied it."""
from __future__ import annotations

from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QMessageBox, QPlainTextEdit, QVBoxLayout)

HELP = ("Change the commands between the \"page\" line and \"end page\" (see the user guide, \"Edit the text of a "
        "page\"). Leave the lines that start with #! and the headings as they are. \"Preview changes…\" shows what "
        "would be written and writes nothing; your text is checked there, and a mistake is shown with its line.")


class TextEditDialog(QDialog):
    def __init__(self, title: str, text: str, parent=None, original: str | None = None):
        super().__init__(parent)
        self.setWindowTitle("Edit the text of " + title)
        self.resize(900, 640)
        self.original = text if original is None else original      # what the page said: `changed` compares with it
        self.editor = QPlainTextEdit()
        self.editor.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setPlainText(text)
        self.help = QLabel(HELP)
        self.help.setWordWrap(True)
        self.buttons = QDialogButtonBox()
        self.preview_button = self.buttons.addButton("Preview changes…", QDialogButtonBox.ButtonRole.AcceptRole)
        self.close_button = self.buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        layout = QVBoxLayout(self)
        layout.addWidget(self.help)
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

    def reject(self) -> None:
        if not self.changed or self.confirm_discard():
            super().reject()
