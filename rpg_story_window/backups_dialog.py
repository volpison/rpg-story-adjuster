"""The list of every change this program made to the project, with a button to put one back (needs PySide6). It shows
what `viewmodel.backup_rows` gives it and decides nothing: whether a change can be put back is the rows' answer, and
the checks that protect your files are the ones Undo makes when the window asks for it."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout

PUT_BACK_TEXT = "Put back this change…"
COLUMNS = ["When", "What", "State"]


class BackupsDialog(QDialog):
    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.rows = list(rows)
        self.chosen = None                                   # the row the person asked to put back, when accepted
        self.setWindowTitle("Backups of this project")
        self.resize(760, 420)
        intro = QLabel("Every change this program made is listed here, newest first. Each one has a backup of the "
                       "files as they were before it. Select a change to read about it.")
        intro.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(COLUMNS))
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setRootIsDecorated(False)
        self.items = []
        for row in self.rows:
            item = QTreeWidgetItem([row.when, row.what, row.state])
            self.tree.addTopLevelItem(item)
            self.items.append(item)
        self.tree.setColumnWidth(0, 130)
        self.tree.setColumnWidth(1, 360)
        self.detail = QLabel("")
        self.detail.setWordWrap(True)
        self.buttons = QDialogButtonBox()
        self.put_back_button = self.buttons.addButton(PUT_BACK_TEXT, QDialogButtonBox.ButtonRole.AcceptRole)
        self.close_button = self.buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.tree)
        layout.addWidget(self.detail)
        layout.addWidget(self.buttons)
        self.tree.currentItemChanged.connect(self._selected)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        if self.items:
            self.tree.setCurrentItem(self.items[0])
        self._selected()

    def current_row(self):
        item = self.tree.currentItem()
        return self.rows[self.items.index(item)] if item in self.items else None

    def _selected(self, *_) -> None:
        row = self.current_row()
        self.detail.setText(row.detail if row else "")
        self.put_back_button.setEnabled(bool(row and row.can_put_back))

    def _accept(self) -> None:
        self.chosen = self.current_row()
        if self.chosen is not None and self.chosen.can_put_back:
            self.accept()
        else:
            self.chosen = None
