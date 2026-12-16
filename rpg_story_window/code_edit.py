"""A text editor for the readable text (needs PySide6): colours, and Enter, Tab and Shift+Tab that follow the
indentation of the text. The rules live in `editorstyle` (pure, tested without a screen); this file only connects
them to Qt."""
from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, Signal
from PySide6.QtGui import (QColor, QFont, QFontDatabase, QGuiApplication, QKeySequence, QPainter, QSyntaxHighlighter, QTextCharFormat,
                           QTextCursor, QTextFormat)
from PySide6.QtWidgets import QPlainTextEdit, QTextEdit, QWidget

from rpg_story_window import editorstyle, viewsettings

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
    """Colours each line by `editorstyle.classify` (or, for the preview of a change, `classify_preview`). One line at
    a time, so a large page stays quick."""
    classify = staticmethod(editorstyle.classify)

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
        for span in self.classify(text):
            start, end = span.start, span.end
            if wide:
                start, end = offsets[start], offsets[end]
            self.setFormat(start, end - start, self.formats[span.kind])


class PreviewHighlighter(RpgsaHighlighter):
    classify = staticmethod(editorstyle.classify_preview)


def apply_theme(edit: QPlainTextEdit, highlighter: RpgsaHighlighter, choice: str) -> str:
    """Colour an editor (its background, its text and the highlighter) for "auto", "light" or "dark"; returns the
    theme that was used."""
    theme = editorstyle.resolve_theme(choice, desktop_is_dark())
    edit.setStyleSheet(f"QPlainTextEdit {{ background-color: {editorstyle.BACKGROUND[theme]}; "
                       f"color: {editorstyle.FOREGROUND[theme]}; }}" + editorstyle.scrollbar_css(theme))
    highlighter.set_theme(theme)
    return theme


def view_font(view: viewsettings.View) -> QFont:
    """The font a view asks for: the system's monospaced one, with its family and size changed when the view says so."""
    font = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
    if view.font_family:
        font.setFamily(view.font_family)
    if view.font_size:
        font.setPointSize(view.font_size)
    return font


def apply_view_basics(edit: QPlainTextEdit, view: viewsettings.View) -> None:
    """Font and wrapping, for any text pane."""
    edit.setFont(view_font(view))
    edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.WidgetWidth if view.wrap
                         else QPlainTextEdit.LineWrapMode.NoWrap)


def system_point_size() -> int:
    """The point size of the system's monospaced font (a font given in pixels has no point size: 10 then)."""
    size = round(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont).pointSizeF())
    return size if size > 0 else 10


class _Gutter(QWidget):
    """The strip of line numbers beside a CodeEdit; it only asks the editor to paint it."""

    def __init__(self, edit):
        super().__init__(edit)
        self.edit = edit

    def sizeHint(self) -> QSize:
        return QSize(self.edit.gutter_width(), 0)

    def paintEvent(self, event) -> None:
        self.edit.paint_gutter(event)


class CodeEdit(QPlainTextEdit):
    zoom_requested = Signal(int)                   # Ctrl+wheel, Ctrl+plus, Ctrl+minus: +1 or -1; Ctrl+0: 0

    def __init__(self, parent=None, choice: str = "auto", highlight: str | None = "rpgsa", view=None):
        super().__init__(parent)
        self._gutter = _Gutter(self)
        self.highlighter = {"rpgsa": RpgsaHighlighter, "preview": PreviewHighlighter}.get(highlight,
                                                                                           RpgsaHighlighter)(self.document())
        if highlight is None:
            self.highlighter.setDocument(None)
        self.view = view or viewsettings.View(theme=choice)
        self._numbers = self.view.numbers                  # the remembered choice shows from the start
        self._gutter.setVisible(self._numbers)
        self.theme = apply_theme(self, self.highlighter, self.view.theme)
        apply_view_basics(self, self.view)
        self._fit()
        self.blockCountChanged.connect(self._fit)
        self.updateRequest.connect(self._scroll_gutter)

    def apply_view(self, view: viewsettings.View) -> None:
        """Colours, font, wrapping and line numbers of a view."""
        self.view = view
        self.theme = apply_theme(self, self.highlighter, view.theme)
        apply_view_basics(self, view)
        self._numbers = view.numbers
        self._gutter.setVisible(view.numbers)
        self._gutter.update()
        self._fit()
        if isinstance(self.highlighter, PreviewHighlighter):
            self.tint_diff()                                   # the tints follow the theme

    def set_theme_choice(self, choice: str) -> None:
        self.apply_view(self.view.changed(theme=choice))

    # -- line numbers --------------------------------------------------------------------------------------

    def gutter_width(self) -> int:
        digits = len(str(max(1, self.blockCount())))
        return 14 + self.fontMetrics().horizontalAdvance("9") * digits

    def _fit(self, *_) -> None:
        """Make room for the numbers (or none), and tab stops for the font."""
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * editorstyle.WIDTH)
        self.setViewportMargins(self.gutter_width() if self._numbers else 0, 0, 0, 0)
        inside = self.contentsRect()
        self._gutter.setGeometry(QRect(inside.left(), inside.top(), self.gutter_width(), inside.height()))

    def _scroll_gutter(self, rect, dy) -> None:
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._fit()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def paint_gutter(self, event) -> None:
        background, numbers = editorstyle.GUTTER[self.theme]
        painter = QPainter(self._gutter)
        painter.fillRect(event.rect(), QColor(background))
        painter.setPen(QColor(numbers))
        painter.setFont(self.font())
        block = self.firstVisibleBlock()
        top = round(self.blockBoundingGeometry(block).translated(self.contentOffset()).top())
        height = self.fontMetrics().height()
        while block.isValid() and top <= event.rect().bottom():
            bottom = top + round(self.blockBoundingRect(block).height())
            if block.isVisible() and bottom >= event.rect().top():
                painter.drawText(0, top, self._gutter.width() - 6, height, Qt.AlignmentFlag.AlignRight,
                                 str(block.blockNumber() + 1))
            block = block.next()
            top = bottom

    # -- the colours behind added and removed lines ---------------------------------------------------------

    def tint_diff(self) -> None:
        """Give each line that a preview adds or removes a full-width tint, like a Git diff."""
        tints = editorstyle.DIFF_TINT[self.theme]
        selections = []
        blocks, lines = [], []
        block = self.document().firstBlock()
        while block.isValid():
            blocks.append(block)
            lines.append(block.text())
            block = block.next()
        for block in blocks:
            kind = editorstyle.diff_line_kind(block.text())
            if kind is not None:
                selection = QTextEdit.ExtraSelection()
                selection.format.setBackground(QColor(tints[kind]))
                selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
                selection.cursor = QTextCursor(block)
                selections.append(selection)
        words = editorstyle.WORD_TINT[self.theme]               # drawn after the line tints, so they lie on top
        for index, spans in editorstyle.word_marks(lines).items():
            text = lines[index]
            offsets = editorstyle.utf16_map(text)
            for start, end in spans:
                selection = QTextEdit.ExtraSelection()
                selection.format.setBackground(QColor(words[editorstyle.diff_line_kind(text)]))
                cursor = QTextCursor(blocks[index])
                cursor.setPosition(blocks[index].position() + offsets[start])
                cursor.setPosition(blocks[index].position() + offsets[end], QTextCursor.MoveMode.KeepAnchor)
                selection.cursor = cursor
                selections.append(selection)
        self.setExtraSelections(selections)

    def setPlainText(self, text: str) -> None:
        super().setPlainText(text)
        if isinstance(self.highlighter, PreviewHighlighter):
            self.tint_diff()

    # -- zoom ------------------------------------------------------------------------------------------------

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if event.modifiers() & Qt.KeyboardModifier.ControlModifier and delta:   # not a sideways scroll
            self.zoom_requested.emit(1 if delta > 0 else -1)
            event.accept()
        else:
            super().wheelEvent(event)

    # -- keys ----------------------------------------------------------------------------------------------

    def keyPressEvent(self, event) -> None:
        key, mods = event.key(), event.modifiers()
        if mods & Qt.KeyboardModifier.ControlModifier and not mods & Qt.KeyboardModifier.AltModifier:
            if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal) or event.matches(QKeySequence.StandardKey.ZoomIn):
                self.zoom_requested.emit(1)
                return
            if key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore) or event.matches(QKeySequence.StandardKey.ZoomOut):
                self.zoom_requested.emit(-1)
                return
            if key == Qt.Key.Key_0:
                self.zoom_requested.emit(0)
                return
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
