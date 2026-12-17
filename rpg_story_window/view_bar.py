"""The small row of controls above a text (needs PySide6): colours, wrapping, line numbers, font. It only says what
the person chose, as a call `on_change(colour=..., wrap=...)`; the window keeps and applies it (`viewsettings`)."""
from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QFont, QKeySequence, QShortcut
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFontComboBox, QHBoxLayout, QLabel,
                               QPushButton, QSpinBox, QVBoxLayout, QWidget)

from rpg_story_window import code_edit, editorstyle, viewsettings

THEME_LABELS = (("auto", "Colours: like the desktop"), ("light", "Colours: light"), ("dark", "Colours: dark"))


class FontDialog(QDialog):
    """A monospaced font and its size. The system's own choice is one click away ("Use the system's font")."""

    def __init__(self, view: viewsettings.View, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Font of the text")
        self.family = QFontComboBox()
        self.family.setFontFilters(QFontComboBox.FontFilter.MonospacedFonts)
        self.size = QSpinBox()
        self.size.setRange(viewsettings.MIN_SIZE, viewsettings.MAX_SIZE)
        self.size.setSuffix(" pt")
        shown = code_edit.view_font(view)
        self.family.setCurrentFont(shown)
        self.size.setValue(view.font_size or code_edit.system_point_size())
        self.sample = QLabel("set switch 150 = OFF   |The \\C[2]road\\C[0] is long.|   0123456789")
        self.system = QPushButton("Use the system's font")
        self.use_system = False
        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        row = QHBoxLayout()
        row.addWidget(self.family, 1)
        row.addWidget(self.size)
        layout = QVBoxLayout(self)
        layout.addLayout(row)
        layout.addWidget(self.sample)
        layout.addWidget(self.system)
        layout.addWidget(self.buttons)
        self.family.currentFontChanged.connect(self._sample)
        self.size.valueChanged.connect(self._sample)
        self.system.clicked.connect(self._pick_system)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self._sample()

    def _sample(self, *_) -> None:
        font = QFont(self.family.currentFont())
        font.setPointSize(self.size.value())
        self.sample.setFont(font)

    def _pick_system(self) -> None:
        self.use_system = True
        self.accept()

    def choice(self) -> dict:
        """What to change in the view."""
        if self.use_system:
            return {"font_family": "", "font_size": 0}
        return {"font_family": self.family.currentFont().family(), "font_size": self.size.value()}


class ViewBar(QWidget):
    def __init__(self, view: viewsettings.View, on_change: Callable, parent=None, numbers: bool = True):
        super().__init__(parent)
        self.on_change = on_change
        self.theme_box = QComboBox()
        for choice, label in THEME_LABELS:
            self.theme_box.addItem(label, choice)
        self.wrap = QCheckBox("Wrap long lines")
        self.numbers = QCheckBox("Line numbers")
        self.numbers.setVisible(numbers)                 # a preview's rows are not lines of the page: no numbers there
        self.font_button = QPushButton("Font…")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in (self.theme_box, self.wrap, self.numbers, self.font_button):
            layout.addWidget(widget)
        layout.addStretch(1)
        self.show_view(view)
        self.theme_box.currentIndexChanged.connect(lambda *_: self._said(theme=self.theme_box.currentData()))
        self.wrap.toggled.connect(lambda on: self._said(wrap=on))
        self.numbers.toggled.connect(lambda on: self._said(numbers=on))
        self.font_button.clicked.connect(self.choose_font)

    def show_view(self, view: viewsettings.View) -> None:
        """Show a view's values in the controls without telling anyone."""
        for widget, setter in ((self.theme_box, lambda: self.theme_box.setCurrentIndex(
                max(0, editorstyle.CHOICES.index(view.theme)))),
                (self.wrap, lambda: self.wrap.setChecked(view.wrap)),
                (self.numbers, lambda: self.numbers.setChecked(view.numbers))):
            widget.blockSignals(True)
            setter()
            widget.blockSignals(False)
        self.view = view

    def _said(self, **changes) -> None:
        self.on_change(**changes)

    def ask_font(self):
        """The font dialog's answer (a dict of changes) or None; one place to replace in tests."""
        dialog = FontDialog(self.view, self)
        return dialog.choice() if dialog.exec() == QDialog.DialogCode.Accepted else None

    def choose_font(self) -> None:
        changes = self.ask_font()
        if changes:
            self._said(**changes)


class ViewController:
    """Joins a text, its ViewBar and the window that remembers the view. `on_view(**changes)` returns the view that
    is now in force (it may refuse a change); without it the change is applied here only."""

    def __init__(self, view: viewsettings.View | None, on_view: Callable | None, edit: code_edit.CodeEdit,
                 numbers: bool = True):
        self.numbers = numbers                          # False: this text never shows line numbers
        self.view = self._own(view or viewsettings.View())
        self.on_view = on_view
        self.edit = edit
        self.edits = [edit]                             # more texts can follow the same bar (the tabs of several files)
        self.bar = ViewBar(self.view, self.changed, numbers=numbers)
        edit.apply_view(self.view)
        edit.zoom_requested.connect(self.zoom)
        # the zoom keys also work while a button of the dialog has the focus, not only while the text has it
        self.shortcuts = []
        for keys, step in (("Ctrl++", 1), ("Ctrl+=", 1), ("Ctrl+-", -1), ("Ctrl+0", 0)):
            shortcut = QShortcut(QKeySequence(keys), edit)
            shortcut.setContext(Qt.ShortcutContext.WindowShortcut)
            shortcut.activated.connect(lambda step=step: self.zoom(step))
            self.shortcuts.append(shortcut)

    def add_edit(self, edit: code_edit.CodeEdit) -> None:
        """Another text that looks like the first one and follows the same bar."""
        self.edits.append(edit)
        edit.apply_view(self.view)
        edit.zoom_requested.connect(self.zoom)

    def changed(self, **changes) -> None:
        new = self._own(self.on_view(**changes) if self.on_view is not None else self.view.changed(**changes))
        self.view = new
        for edit in self.edits:
            edit.apply_view(new)
        self.bar.show_view(new)

    def _own(self, view: viewsettings.View) -> viewsettings.View:
        return view if self.numbers else view.changed(numbers=False)

    def zoom(self, step: int) -> None:
        if step == 0:
            self.changed(font_size=0)
        else:
            self.changed(font_size=viewsettings.zoomed(self.view.font_size, step, code_edit.system_point_size()))
