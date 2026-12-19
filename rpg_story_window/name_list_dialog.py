"""A plain list of names in a small window (needs PySide6): every file of a change, one per line, with a box to
narrow it and a button to copy it. It shows what it is given and changes nothing."""
from __future__ import annotations

from PySide6.QtWidgets import (QApplication, QDialog, QDialogButtonBox, QLabel, QLineEdit, QListWidget,
                               QVBoxLayout)

COPY_TEXT = "Copy the names"


class NameListDialog(QDialog):
    def __init__(self, title: str, intro: str, names, parent=None):
        super().__init__(parent)
        self.names = [str(n) for n in names]
        self.setWindowTitle(title)
        self.resize(420, 480)
        self.intro = QLabel(intro)
        self.intro.setWordWrap(True)
        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Type to narrow the list")
        self.filter.setClearButtonEnabled(True)
        self.list = QListWidget()
        self.list.addItems(self.names)
        self.count = QLabel("")
        self.buttons = QDialogButtonBox()
        self.copy_button = self.buttons.addButton(COPY_TEXT, QDialogButtonBox.ButtonRole.ActionRole)
        self.close_button = self.buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        self.copy_button.setAutoDefault(False)
        layout = QVBoxLayout(self)
        layout.addWidget(self.intro)
        layout.addWidget(self.filter)
        layout.addWidget(self.list, 1)
        layout.addWidget(self.count)
        layout.addWidget(self.buttons)
        self.filter.textChanged.connect(self._narrow)
        self.copy_button.clicked.connect(self.copy)
        self.buttons.rejected.connect(self.reject)
        self._narrow()

    def shown(self) -> list:
        """The names that match the box (all of them when it is empty), in the given order."""
        word = self.filter.text().strip().lower()
        return [n for n in self.names if word in n.lower()]

    def _narrow(self, *_) -> None:
        shown = self.shown()
        self.list.clear()
        self.list.addItems(shown)
        total = len(self.names)
        self.count.setText(f"{total} {'name' if total == 1 else 'names'}" if len(shown) == total
                           else f"{len(shown)} of {total}")
        self.copy_button.setEnabled(bool(shown))

    def copy(self) -> None:
        """Put the names that are shown, one per line, on the clipboard."""
        QApplication.clipboard().setText("\n".join(self.shown()))
