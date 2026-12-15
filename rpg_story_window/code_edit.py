"""A text editor for the readable text (needs PySide6): colours, and Enter, Tab and Shift+Tab that follow the
indentation of the text. The rules live in `editorstyle` (pure, tested without a screen); this file only connects
them to Qt."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QGuiApplication, QSyntaxHighlighter, QTextCharFormat, QTextCursor
from PySide6.QtWidgets import QPlainTextEdit

from rpg_story_window import editorstyle

LOOK_BACK = 3000                                   # lines above the cursor that the indentation rules look at


def desktop_is_dark() -> bool:
    """Whether the desktop is in dark mode. Asked of the application, never of a widget: a widget that was given
    colours (a style sheet) reports those, and "like the desktop" would then stay as it was."""
    app = QGuiApplication.instance()
    if app is None:
        return False
    try:
        scheme = app.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
    except AttributeError:                           # an older Qt has no colour scheme: the palette says it
        pass
    return app.palette().window().color().lightness() < 128


def _format(style: editorstyle.Style) -> QTextCharFormat:
    fmt = QTextCharFormat()
    fmt.setForeground(QColor(style.colour))
    if style.bold:
        fmt.setFontWeight(QFont.Weight.Bold)
    fmt.setFontItalic(style.italic)
    return fmt


class RpgsaHighlighter(QSyntaxHighlighter):
    """Colours each line by `editorstyle.classify`. One line at a time, so a large page stays quick."""

    def __init__(self, document, theme: str = "light"):
        super().__init__(document)
        self.formats = {}
        self.set_theme(theme, rehighlight=False)

    def set_theme(self, theme: str, rehighlight: bool = True) -> None:
        table = editorstyle.THEMES.get(theme, editorstyle.LIGHT)
        self.formats = {kind: _format(style) for kind, style in table.items()}
        if rehighlight:
            self.rehighlight()

    def highlightBlock(self, text: str) -> None:
        wide = any(ord(c) > 0xFFFF for c in text)               # Qt counts UTF-16 units: an emoji is two of them
        offsets = editorstyle.utf16_map(text) if wide else None
        for span in editorstyle.classify(text):
            start, end = span.start, span.end
            if wide:
                start, end = offsets[start], offsets[end]
            self.setFormat(start, end - start, self.formats[span.kind])


def apply_theme(edit: QPlainTextEdit, highlighter: RpgsaHighlighter, choice: str) -> str:
    """Colour an editor (its background, its text and the highlighter) for "auto", "light" or "dark"; returns the
    theme that was used."""
    theme = editorstyle.resolve_theme(choice, desktop_is_dark())
    edit.setStyleSheet(f"QPlainTextEdit {{ background-color: {editorstyle.BACKGROUND[theme]}; "
                       f"color: {editorstyle.FOREGROUND[theme]}; }}")
    highlighter.set_theme(theme)
    return theme


class CodeEdit(QPlainTextEdit):
    def __init__(self, parent=None, choice: str = "auto"):
        super().__init__(parent)
        self.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        self.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * editorstyle.WIDTH)
        self.highlighter = RpgsaHighlighter(self.document())
        self.theme = apply_theme(self, self.highlighter, choice)

    def set_theme_choice(self, choice: str) -> None:
        self.theme = apply_theme(self, self.highlighter, choice)

    # -- keys ----------------------------------------------------------------------------------------------

    def keyPressEvent(self, event) -> None:
        key, mods = event.key(), event.modifiers()
        plain = not (mods & (Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier
                             | Qt.KeyboardModifier.MetaModifier))
        if self.isReadOnly() or not plain:
            super().keyPressEvent(event)
        elif key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self._enter()
        elif key == Qt.Key.Key_Tab:
            self._indent()
        elif key == Qt.Key.Key_Backtab:
            self._dedent()
        else:
            super().keyPressEvent(event)

    def _lines_above(self, block) -> list:
        lines = []
        previous = block.previous()
        while previous.isValid() and len(lines) < LOOK_BACK:
            lines.append(previous.text())
            previous = previous.previous()
        lines.reverse()
        return lines

    def _enter(self) -> None:
        cursor = self.textCursor()
        cursor.beginEditBlock()                             # one Undo puts back the selection and the line end
        if cursor.hasSelection():
            cursor.removeSelectedText()
        block = cursor.block()
        column = cursor.position() - block.position()                       # UTF-16 units, for the cursor
        before = block.text()[:editorstyle.from_utf16(block.text(), column)]   # characters, for the rules
        placed, indent = editorstyle.enter(self._lines_above(block), before)
        if placed != before:                                # a closer or divider moves back to its opener
            cursor.setPosition(block.position())
            cursor.setPosition(block.position() + column, QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(placed)
        cursor.insertText("\n" + " " * indent)
        cursor.endEditBlock()
        self.setTextCursor(cursor)
        self.ensureCursorVisible()

    def _selected_blocks(self, cursor) -> list:
        first = self.document().findBlock(cursor.selectionStart())
        end = self.document().findBlock(cursor.selectionEnd())
        if cursor.selectionEnd() == end.position() and end != first:
            end = end.previous()                            # a selection that ends at the start of a line
        blocks = []
        while first.isValid():
            blocks.append(first)
            if first == end:
                break
            first = first.next()
        return blocks

    def _indent(self) -> None:
        cursor = self.textCursor()
        if not cursor.hasSelection():
            column = cursor.position() - cursor.block().position()
            cursor.insertText(" " * editorstyle.tab_stop(column))
            return
        cursor.beginEditBlock()
        for block in self._selected_blocks(cursor):
            if block.text().strip():
                edit = QTextCursor(block)
                edit.insertText(" " * editorstyle.WIDTH)
        cursor.endEditBlock()

    def _dedent(self) -> None:
        cursor = self.textCursor()
        blocks = self._selected_blocks(cursor) if cursor.hasSelection() else [cursor.block()]
        cursor.beginEditBlock()
        for block in blocks:
            amount = editorstyle.dedent_amount(block.text())
            if amount:
                edit = QTextCursor(block)
                edit.movePosition(QTextCursor.MoveOperation.Right, QTextCursor.MoveMode.KeepAnchor, amount)
                edit.removeSelectedText()
        cursor.endEditBlock()
