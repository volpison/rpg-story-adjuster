"""Find a word in the text of the whole project and choose what to replace (needs PySide6). It lists what
`textsearch.find` gives it, with a tick for every place, and hands back a `viewmodel.SearchRequest`; it changes
nothing. The window turns the request into a preview."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from rpg_story_window import viewmodel

PREVIEW_TEXT = "Preview the replacement…"
COLUMNS = ["File", "Where", "Line", "Text"]


class SearchDialog(QDialog):
    def __init__(self, texts: dict, parent=None, request: viewmodel.SearchRequest | None = None):
        super().__init__(parent)
        self.texts = texts
        self.request = None                                   # set when accepted
        self.result = None                                    # the last search
        self.searched = None                                  # what that search asked for (the list belongs to it)
        self.items = []                                       # (item, match)
        self.place = None                                     # the match to show in the tree, when asked for
        self.state = None                                     # the search as it stands, for the next time
        self.setWindowTitle("Find and replace in the whole project")
        self.resize(980, 620)
        intro = QLabel("Type a word or phrase and press Find. Every place in the text of your events is listed; "
                       "untick the ones to leave alone. \"Preview the replacement\" shows what would be written "
                       "and changes nothing.")
        intro.setWordWrap(True)
        self.find_edit = QLineEdit()
        self.find_edit.setPlaceholderText("Find")
        self.replace_edit = QLineEdit()
        self.replace_edit.setPlaceholderText("Replace with (empty removes the word)")
        self.find_button = QPushButton("Find")
        self.case_box = QCheckBox("Match case")
        self.word_box = QCheckBox("Whole word")
        self.everywhere_box = QCheckBox("Also in names, speakers and choices (not only in the text lines)")
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(COLUMNS))
        self.tree.setHeaderLabels(COLUMNS)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.show_button = QPushButton("Show in the tree")
        self.show_button.setToolTip("Closes this window and selects the event and page of the chosen place. "
                                    "Open it again to find your search as you left it.")
        self.all_button = QPushButton("Tick all")
        self.none_button = QPushButton("Untick all")
        self.buttons = QDialogButtonBox()
        self.preview_button = self.buttons.addButton(PREVIEW_TEXT, QDialogButtonBox.ButtonRole.AcceptRole)
        self.cancel_button = self.buttons.addButton("Close", QDialogButtonBox.ButtonRole.RejectRole)
        top = QHBoxLayout()
        top.addWidget(self.find_edit, 1)
        top.addWidget(self.replace_edit, 1)
        top.addWidget(self.find_button)
        options = QHBoxLayout()
        options.addWidget(self.case_box)
        options.addWidget(self.word_box)
        options.addWidget(self.everywhere_box)
        options.addStretch(1)
        ticks = QHBoxLayout()
        ticks.addWidget(self.all_button)
        ticks.addWidget(self.none_button)
        ticks.addStretch(1)
        ticks.addWidget(self.show_button)
        layout = QVBoxLayout(self)
        layout.addWidget(intro)
        layout.addLayout(top)
        layout.addLayout(options)
        layout.addWidget(self.status)
        layout.addWidget(self.tree, 1)
        layout.addLayout(ticks)
        layout.addWidget(self.buttons)
        for button in (self.find_button, self.all_button, self.none_button, self.show_button, self.preview_button,
                       self.cancel_button):
            button.setAutoDefault(False)                      # Enter in a box must not press a button and redo the search
        self.find_button.clicked.connect(self.find)
        self.find_edit.returnPressed.connect(self.find)
        self.all_button.clicked.connect(lambda: self._tick_all(True))
        self.none_button.clicked.connect(lambda: self._tick_all(False))
        self.tree.itemChanged.connect(self._refresh)
        self.tree.currentItemChanged.connect(self._refresh)
        self.tree.itemDoubleClicked.connect(lambda item, _column: self.show_place(item))
        self.show_button.clicked.connect(lambda: self.show_place())
        self.find_edit.textEdited.connect(self._search_changed)
        for box in (self.case_box, self.word_box, self.everywhere_box):
            box.toggled.connect(self._search_changed)
        self.replace_edit.textChanged.connect(self._refresh)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        if request is not None:                               # back from a refused preview: the same search again
            self.find_edit.setText(request.needle)
            self.replace_edit.setText(request.replacement)
            self.case_box.setChecked(request.match_case)
            self.word_box.setChecked(request.whole_word)
            self.everywhere_box.setChecked(request.everywhere)
            self.find(skip=request.skip)
        else:
            self._refresh()

    def _request(self, skip=frozenset()) -> viewmodel.SearchRequest:
        return viewmodel.SearchRequest(self.find_edit.text(), self.replace_edit.text(), self.case_box.isChecked(),
                                       self.word_box.isChecked(), self.everywhere_box.isChecked(), frozenset(skip))

    def find(self, *_, skip=frozenset()) -> None:
        """Search the texts and list every place, all ticked except `skip`."""
        request = self._request()
        self.searched = request
        self.tree.blockSignals(True)
        self.tree.clear()
        self.items = []
        try:
            self.result = viewmodel.search_texts(self.texts, request)
        except ValueError as e:
            self.result = None
            self.status.setText(str(e))
            self.tree.blockSignals(False)
            self._refresh()
            return
        for match in self.result.matches:
            item = QTreeWidgetItem([match.file, match.where, str(match.line), match.shown])
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(0, Qt.CheckState.Unchecked if match.key in skip else Qt.CheckState.Checked)
            self.tree.addTopLevelItem(item)
            self.items.append((item, match))
        self.tree.blockSignals(False)
        for column in range(len(COLUMNS) - 1):
            self.tree.resizeColumnToContents(column)
        self._refresh()

    def _search_changed(self, *_) -> None:
        """The word or an option changed after Find: the list no longer answers what is typed, so it cannot be
        replaced from until Find runs again (a change of the replacement alone is fine)."""
        self._refresh()

    def _tick_all(self, on: bool) -> None:
        self.tree.blockSignals(True)
        for item, _ in self.items:
            item.setCheckState(0, Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
        self.tree.blockSignals(False)
        self._refresh()

    @property
    def ticked(self) -> int:
        return sum(1 for item, _ in self.items if item.checkState(0) == Qt.CheckState.Checked)

    def _stale(self) -> bool:
        return self.searched is not None and self._request().criteria != self.searched.criteria

    def current_match(self):
        item = self.tree.currentItem()
        return next((match for row, match in self.items if row is item), None)

    def show_place(self, item=None) -> None:
        """Ask the window to show the event and page of a place in its tree: the dialog closes, and what was searched
        and ticked is kept (`state`) for the next time it opens."""
        match = next((m for row, m in self.items if row is item), None) if item is not None else self.current_match()
        if match is None or not match.owner:
            return
        self.place = match
        self.state = self._state()
        self.reject()

    def _state(self) -> viewmodel.SearchRequest:
        """The search as it stands: what is typed and set now (the word may be empty) and, when the list still
        belongs to it, what is unticked. Unticked places belong to the search that listed them: if the word or an
        option was changed after Find, they are not carried over."""
        request = self._request()
        if self.searched is not None and request.criteria == self.searched.criteria:
            skip = {match.key for row, match in self.items if row.checkState(0) != Qt.CheckState.Checked}
            request = viewmodel.SearchRequest(request.needle, request.replacement, request.match_case,
                                              request.whole_word, request.everywhere, frozenset(skip))
        return request

    def reject(self) -> None:
        if self.state is None:
            self.state = self._state()
        super().reject()

    def _refresh(self, *_) -> None:
        current = self.current_match()
        self.show_button.setEnabled(current is not None and bool(current.owner))
        if self._stale():
            self.preview_button.setEnabled(False)
            self.status.setText("The search changed. Press Find to list the places again.")
            return
        result = self.result
        if result is None:
            self.preview_button.setEnabled(False)
            if not self.find_edit.text():
                self.status.setText("")
            return
        if result.total == 0:
            self.status.setText("Not found. Nothing in the text of your events matches.")
        else:
            files = f"{result.files} file{'s' if result.files != 1 else ''}"
            line = f"{result.total} place{'s' if result.total != 1 else ''} in {files}"
            if result.truncated:
                line += (f". Only the first {len(result.matches)} are listed, so nothing can be replaced yet: "
                         "make the search narrower (a longer phrase, Match case or Whole word)")
            else:
                line += f", {self.ticked} ticked"
            self.status.setText(line + ".")
        self.preview_button.setEnabled(bool(self.ticked) and not result.truncated)

    def accept(self) -> None:
        if not self.preview_button.isEnabled():
            return
        self.request = self._state()
        self.state = self.request
        super().accept()
