"""The find box of the text editors (needs PySide6): a strip under the text with a box, Previous and Next, "Match
case" and "Whole word". It looks only in the text of the editor it is given (in the tabs of several files, the tab
that is showing) and only selects; it never changes the text. What matches is decided by
`rpg_story_adjuster.textsearch` (pure, tested without a screen); this file only connects it to Qt."""
from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut, QTextCursor
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QWidget

from rpg_story_adjuster import textsearch
from rpg_story_window import editorstyle


class _Box(QLineEdit):
    """The word box: Enter goes to the next place, Shift+Enter to the previous one, Esc closes the bar."""
    forward = Signal()
    backward = Signal()
    closed = Signal()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            (self.backward if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else self.forward).emit()
        elif key == Qt.Key.Key_Escape:
            self.closed.emit()
        else:
            super().keyPressEvent(event)


class FindBar(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.edit = None
        self._signals = []                                 # what refreshes the count: text, cursor, selection
        self._escape = None                                # Esc at the level of the dialog, on while the bar is open
        self._later = QTimer(self)
        self._later.setSingleShot(True)
        self._later.setInterval(150)                       # a big text is not searched at every key
        self._later.timeout.connect(self.refresh_count)
        self.box = _Box()
        self.box.setPlaceholderText("Find in this text")
        self.box.setClearButtonEnabled(True)
        self.previous_button = QPushButton("Previous")
        self.next_button = QPushButton("Next")
        self.match_case = QCheckBox("Match case")
        self.whole_word = QCheckBox("Whole word")
        self.count = QLabel("")
        self.close_button = QPushButton("Close find")
        for button in (self.previous_button, self.next_button, self.close_button):
            button.setAutoDefault(False)                  # Enter in the box must not press a button of the dialog
            button.setDefault(False)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.box, 1)
        for widget in (self.previous_button, self.next_button, self.match_case, self.whole_word, self.count,
                       self.close_button):
            layout.addWidget(widget)
        self.box.textChanged.connect(self.typed)
        self.box.forward.connect(self.go_next)
        self.box.backward.connect(self.go_previous)
        self.box.closed.connect(self.close_bar)
        self.next_button.clicked.connect(self.go_next)
        self.previous_button.clicked.connect(self.go_previous)
        self.close_button.clicked.connect(self.close_bar)
        self.match_case.toggled.connect(self.typed)
        self.whole_word.toggled.connect(self.typed)
        self.setVisible(False)

    def attach_to(self, dialog) -> None:
        """Ctrl+F anywhere in the dialog opens the bar (F3 and Shift+F3 go on to the next and previous place)."""
        for keys, action in (("Ctrl+F", self.open_bar), ("F3", self.go_next), ("Shift+F3", self.go_previous)):
            shortcut = QShortcut(QKeySequence(keys), dialog)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(action)
        self._escape = QShortcut(QKeySequence("Esc"), dialog)      # whatever has the focus: the bar closes, not the dialog
        self._escape.setContext(Qt.ShortcutContext.WindowShortcut)
        self._escape.activated.connect(self.close_bar)
        self._escape.setEnabled(not self.isHidden())

    def setVisible(self, visible: bool) -> None:
        super().setVisible(visible)
        if self._escape is not None:
            self._escape.setEnabled(visible)               # with the bar closed, Esc leaves the dialog as usual

    def set_edit(self, edit) -> None:
        """The text to look in (another tab came forward): the count is worked out again for it."""
        for signal in self._signals:                       # leave the text that was showing
            try:
                signal.disconnect(self._later.start)
            except (RuntimeError, TypeError):              # the text is gone already
                pass
        self.edit = edit
        self._signals = []
        if edit is not None:                               # its text, the cursor and the selection all change the count
            self._signals = [edit.document().contentsChanged, edit.cursorPositionChanged, edit.selectionChanged]
            for signal in self._signals:
                signal.connect(self._later.start)
        self.typed()

    # -- opening and closing -----------------------------------------------------------------------------------

    def open_bar(self) -> None:
        self.setVisible(True)
        if self.edit is not None:
            selected = self.edit.textCursor().selectedText()
            if selected and "\u2029" not in selected and len(selected) <= 200:   # a one-line selection is the word
                self.box.setText(selected)
        self.box.setFocus()
        self.box.selectAll()
        self.typed()

    def close_bar(self) -> None:
        self.setVisible(False)
        if self.edit is not None:
            self.edit.setFocus()                           # the selected place stays, the person goes on typing

    # -- finding ---------------------------------------------------------------------------------------------

    def _options(self) -> dict:
        return {"match_case": self.match_case.isChecked(), "whole_word": self.whole_word.isChecked()}

    def _step(self, backwards: bool = False, stay: bool = False):
        text = self.edit.toPlainText()
        cursor = self.edit.textCursor()
        offsets = editorstyle.utf16_map(text)             # Qt counts UTF-16 units: an emoji is two of them
        start, end = (editorstyle.from_utf16(text, cursor.selectionStart()),
                      editorstyle.from_utf16(text, cursor.selectionEnd()))
        found = textsearch.step(text, self.box.text(), start, end, backwards=backwards, stay=stay, **self._options())
        return found, offsets

    def _show(self, found, offsets) -> None:
        if found.span is None:
            self.count.setText("Not found" if self.box.text() else "")
            return
        cursor = self.edit.textCursor()
        cursor.setPosition(offsets[found.span[0]])
        cursor.setPosition(offsets[found.span[1]], QTextCursor.MoveMode.KeepAnchor)
        self.edit.setTextCursor(cursor)
        self.edit.ensureCursorVisible()
        self.count.setText(f"{found.number} of {found.total}")

    def typed(self, *_) -> None:
        """The word or an option changed: stay on the place that is selected, or go to the first one after the cursor."""
        if self.edit is None or self.isHidden():           # a closed bar leaves the selection alone
            return
        try:
            found, offsets = self._step(stay=True)
        except ValueError:                                 # an empty word
            self.count.setText("")
            return
        self._show(found, offsets)

    def refresh_count(self) -> None:
        """The text changed (typing, Undo, a reload from the own editor): count again and move nothing."""
        if self.edit is None or self.isHidden() or not self.box.text():
            return
        text = self.edit.toPlainText()
        cursor = self.edit.textCursor()
        found = textsearch.position(text, self.box.text(), editorstyle.from_utf16(text, cursor.selectionStart()),
                                    editorstyle.from_utf16(text, cursor.selectionEnd()), **self._options())
        if not found.total:
            self.count.setText("Not found")
        else:
            self.count.setText(f"{found.number} of {found.total}" if found.number else f"{found.total} found")

    def go_next(self) -> None:
        self._go(False)

    def go_previous(self) -> None:
        self._go(True)

    def _go(self, backwards: bool) -> None:
        if self.edit is None or not self.box.text():
            if self.isHidden():
                self.open_bar()                            # F3 with the bar closed: open it
            return
        if self.isHidden():
            self.setVisible(True)
        found, offsets = self._step(backwards=backwards)
        self._show(found, offsets)
