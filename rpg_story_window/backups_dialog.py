"""The list of every change this program made to the project, with a button to put one back (needs PySide6). It shows
what `viewmodel.backup_rows` gives it and decides nothing: whether a change can be put back is the rows' answer, and
the checks that protect your files are the ones Undo makes when the window asks for it."""
from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QTreeWidget, QTreeWidgetItem, QVBoxLayout

from rpg_story_window import viewmodel
from rpg_story_window.name_list_dialog import NameListDialog

PUT_BACK_TEXT = "Put back this change…"
SHOW_FILES_TEXT = "Show the files…"
COLUMNS = ["When", "What", "State"]


class BackupsDialog(QDialog):
    def __init__(self, rows, parent=None):
        super().__init__(parent)
        self.rows = list(rows)
        self.chosen = None                                   # the row the person asked to put back, when accepted
        self.setWindowTitle("Undo and backups")
        self.resize(760, 420)
        intro = QLabel("Every change this program made is listed here, newest first. Each one has a backup of the "
                       "files as they were before it. The last change that has not been put back is selected: press \"Put back this "
                       "change…\" to undo it, or select another one to read about it first.")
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
        self.files_button = self.buttons.addButton(SHOW_FILES_TEXT, QDialogButtonBox.ButtonRole.ActionRole)
        self.close_button = self.buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        self.files_button.setAutoDefault(False)
        self.run_names = lambda dialog: dialog.exec()        # the small window of names (a test can replace it)
        self.names_dialog = None
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addWidget(self.tree)
        layout.addWidget(self.detail)
        layout.addWidget(self.buttons)
        self.tree.currentItemChanged.connect(self._selected)
        self.files_button.clicked.connect(self.show_files)
        self.buttons.accepted.connect(self._accept)
        self.buttons.rejected.connect(self.reject)
        if self.items:
            # the last change Undo would take: it is never skipped for an older one. When it cannot be put back
            # (a later edit touched its files) it is still the one selected, with the reason, and the button is off
            newest = next((i for i, row in zip(self.items, self.rows) if row.undoable), self.items[0])
            self.tree.setCurrentItem(newest)
        self._selected()

    def current_row(self):
        item = self.tree.currentItem()
        return self.rows[self.items.index(item)] if item in self.items else None

    def _selected(self, *_) -> None:
        row = self.current_row()
        self.detail.setText(row.detail if row else "")
        self.put_back_button.setEnabled(bool(row and row.can_put_back))
        # the sentence above names only the first files of a long change: the full list is one click away
        self.files_button.setVisible(bool(row and len(row.files) > viewmodel.SHOWN_FILES + 1))

    def show_files(self) -> None:
        """Every file of the selected change in a small window."""
        row = self.current_row()
        if row is None:
            return
        self.names_dialog = NameListDialog(
            "Files of this change", f"The change from {row.when} changed {len(row.files)} files.", row.files, self)
        try:
            self.run_names(self.names_dialog)
        finally:                                            # closing only hides it: give it back to Qt, as the window does
            later = getattr(self.names_dialog, "deleteLater", None)
            if callable(later):
                later()
            self.names_dialog = None

    def _accept(self) -> None:
        self.chosen = self.current_row()
        if self.chosen is not None and self.chosen.can_put_back:
            self.accept()
        else:
            self.chosen = None
