"""Pick the files whose text is edited together (needs PySide6). It lists what `viewmodel.files_with_text` gives it
and hands back the names that were ticked; it decides nothing."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QListWidget, QListWidgetItem, QVBoxLayout

EDIT_TEXT = "Edit the text of these files…"


class FilesDialog(QDialog):
    def __init__(self, files, parent=None, preselected=()):
        super().__init__(parent)
        self.setWindowTitle("Edit the text of several files")
        self.resize(520, 420)
        intro = QLabel("Tick the files to edit together. Each one opens in its own tab, and one preview, one Apply "
                       "and one Undo cover all of them.")
        intro.setWordWrap(True)
        self.names = [name for name, _ in files]
        self.list = QListWidget()
        self.items = []
        for name, summary in files:
            item = QListWidgetItem(f"{name}   ({summary})")
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if name in preselected else Qt.CheckState.Unchecked)
            self.list.addItem(item)
            self.items.append(item)
        self.buttons = QDialogButtonBox()
        self.ok_button = self.buttons.addButton(EDIT_TEXT, QDialogButtonBox.ButtonRole.AcceptRole)
        self.cancel_button = self.buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.list)
        layout.addWidget(self.buttons)
        self.list.itemChanged.connect(self._refresh)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self._refresh()

    @property
    def chosen(self) -> list:
        """The ticked file names, in the order of the list."""
        return [name for name, item in zip(self.names, self.items) if item.checkState() == Qt.CheckState.Checked]

    def _refresh(self, *_) -> None:
        self.ok_button.setEnabled(bool(self.chosen))
