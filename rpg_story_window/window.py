"""The window: a tree of the project on the left, the inspector on the right. Read-only.

Needs PySide6. All it decides is how things look; what they are comes from `viewmodel.py`. Select a command and
the right side shows the records of its list (as the file has them) and the text of its list, with the selected
command's records and lines marked, together."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QColor, QFontDatabase, QKeySequence, QTextCursor, QTextFormat
from PySide6.QtWidgets import (QApplication, QFileDialog, QLabel, QMainWindow, QMessageBox, QPlainTextEdit, QSplitter,
                               QTextEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from rpg_story_adjuster.project import ProjectError
from rpg_story_window import viewmodel

EMPTY_HELP = ("Open a project folder with File → Open project… (the folder with the game, or its data folder).\n"
              "Nothing is ever changed: this window only reads.")


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RPG Story Adjuster")
        self.resize(1300, 800)
        self.loaded = None
        self._nodes: dict = {}                              # key stored in a tree row -> its explore.Node
        self._next_key = 0

        mono = QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Project", "Summary"])
        self.tree.setColumnWidth(0, 380)
        self.properties = QPlainTextEdit()
        self.properties.setReadOnly(True)
        self.records = QPlainTextEdit()
        self.text = QPlainTextEdit()
        for edit in (self.records, self.text):
            edit.setReadOnly(True)
            edit.setFont(mono)
            edit.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.help = QLabel(EMPTY_HELP)
        self.help.setAlignment(Qt.AlignmentFlag.AlignCenter)

        panes = QSplitter(Qt.Orientation.Horizontal)
        panes.addWidget(self._titled("Records, as the file has them", self.records))
        panes.addWidget(self._titled("Text, as print writes it", self.text))
        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(self._titled("Properties", self.properties))
        right.addWidget(panes)
        right.setSizes([140, 640])
        main = QSplitter(Qt.Orientation.Horizontal)
        main.addWidget(self.tree)
        main.addWidget(right)
        main.setSizes([480, 820])

        holder = QWidget()
        layout = QVBoxLayout(holder)
        layout.addWidget(self.help)
        layout.addWidget(main)
        main.setVisible(False)
        self._main = main
        self.setCentralWidget(holder)

        open_action = QAction("Open project…", self)
        open_action.setShortcut(QKeySequence.StandardKey.Open)
        open_action.triggered.connect(self.choose_project)
        quit_action = QAction("Exit", self)
        quit_action.setShortcut(QKeySequence.StandardKey.Quit)
        quit_action.triggered.connect(self.close)
        menu = self.menuBar().addMenu("File")
        menu.addAction(open_action)
        menu.addSeparator()
        menu.addAction(quit_action)
        self.statusBar().showMessage("No project open.")

        self.tree.itemExpanded.connect(self._expanded)
        self.tree.currentItemChanged.connect(self._selected)

    @staticmethod
    def _titled(title: str, widget: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(title))
        layout.addWidget(widget)
        return box

    # ---------------------------------------------------------------- opening
    def choose_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Open a project folder")
        if folder:
            self.open_project(folder)

    def open_project(self, path) -> bool:
        QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            loaded = viewmodel.load(path)
        except ProjectError as e:
            QMessageBox.warning(self, "Cannot open this project", str(e))
            return False
        finally:
            QApplication.restoreOverrideCursor()
        self.loaded = loaded
        self.tree.clear()
        self._nodes.clear()
        self._clear_inspector()
        if loaded.empty:
            self._main.setVisible(False)
            self.help.setVisible(True)
            self.help.setText("There are no events with commands in this project yet.\n"
                              "Add an event with at least one command in RPG Maker MZ, save, and open it again.")
        else:
            self.help.setVisible(False)
            self._main.setVisible(True)
            self._fill(self.tree.invisibleRootItem(), loaded.tree)
        problems = len(loaded.problems)
        self.statusBar().showMessage(f"{loaded.folder}" + (f"  ·  {problems} problem(s): {loaded.problems[0]}"
                                                           if problems else ""))
        self.setWindowTitle(f"RPG Story Adjuster — {loaded.folder}")
        return True

    # ---------------------------------------------------------------- the tree
    def _fill(self, parent: QTreeWidgetItem, nodes) -> None:
        for node in nodes:
            item = QTreeWidgetItem([viewmodel.title_of(node), node.summary])
            key = self._next_key
            self._next_key += 1
            self._nodes[key] = node
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            parent.addChild(item)
            if node.children:
                self._fill(item, node.children)
            elif node.expandable:
                item.addChild(QTreeWidgetItem(["…"]))      # replaced with the commands when it is opened
                item.setData(1, Qt.ItemDataRole.UserRole, "lazy")

    def _node_of(self, item: QTreeWidgetItem):
        key = item.data(0, Qt.ItemDataRole.UserRole)
        return self._nodes.get(key) if key is not None else None

    def _expanded(self, item: QTreeWidgetItem) -> None:
        if item.data(1, Qt.ItemDataRole.UserRole) != "lazy":
            return
        item.setData(1, Qt.ItemDataRole.UserRole, None)
        node = self._node_of(item)
        item.takeChildren()
        if node is not None and self.loaded is not None:
            self._fill(item, viewmodel.children(self.loaded, node))

    # ---------------------------------------------------------------- the inspector
    def _clear_inspector(self) -> None:
        for edit in (self.properties, self.records, self.text):
            edit.clear()
            edit.setExtraSelections([])

    def _selected(self, current, previous) -> None:
        self._clear_inspector()
        node = self._node_of(current) if current is not None else None
        if node is None or self.loaded is None:
            return
        info = viewmodel.details(self.loaded, node)
        self.properties.setPlainText("\n".join(f"{name}: {value}" for name, value in info.properties))
        view = viewmodel.list_view(self.loaded, node)
        if view is None:
            return
        self.records.setPlainText("\n".join(f"{i + 1:>4}  {line}" for i, line in enumerate(view.records)))
        self.text.setPlainText("\n".join(view.text))
        self._mark(self.records, view.record_range)
        self._mark(self.text, view.text_range)

    @staticmethod
    def _mark(edit: QPlainTextEdit, line_range: tuple) -> None:
        """Colour the lines [start, stop) of `edit` and scroll to the first one."""
        color = QColor(edit.palette().highlight().color())
        color.setAlpha(110)
        selections = []
        document = edit.document()
        for number in range(line_range[0], min(line_range[1], document.blockCount())):
            selection = QTextEdit.ExtraSelection()
            selection.format.setBackground(color)
            selection.format.setProperty(QTextFormat.Property.FullWidthSelection, True)
            selection.cursor = QTextCursor(document.findBlockByNumber(number))
            selections.append(selection)
        edit.setExtraSelections(selections)
        if selections:
            cursor = QTextCursor(document.findBlockByNumber(line_range[0]))
            edit.setTextCursor(cursor)
            edit.centerCursor()
