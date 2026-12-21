"""The window: a tree of the project on the left, the inspector on the right. Read-only.

Needs PySide6. All it decides is how things look; what they are comes from `viewmodel/`. Select a command and
the right side shows the records of its list (as the file has them) and the text of its list, with the selected
command's records and lines marked, together."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (QComboBox, QCompleter, QDialog, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QMainWindow, QMessageBox, QPushButton,
                               QSplitter, QTreeWidget, QVBoxLayout, QWidget)

from rpg_story_window import code_edit, viewmodel, viewsettings
from rpg_story_window.window_editing import EditingMixin
from rpg_story_window.window_look import LookMixin
from rpg_story_window.window_search import SearchMixin
from rpg_story_window.window_tree import EMPTY_HELP, USES_HELP, TreeMixin


class MainWindow(TreeMixin, EditingMixin, LookMixin, SearchMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("RPG Story Adjuster")
        self.resize(1300, 800)
        self.loaded = None
        self._nodes: dict = {}                              # key stored in a tree row -> its explore.Node
        self._trails: dict = {}                             # the same key -> the row's address (kept here: a tuple does not survive being stored in a Qt row)
        self._printed = None                                # (loaded, {file: printed text}) for find and replace
        self._last_search = None                            # the last search of that dialog, to open it again as left
        self._next_key = 0

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Project", "Summary"])
        self.tree.setColumnWidth(0, 380)
        self.view = viewsettings.load()                      # colours, font, wrapping, line numbers: kept between runs
        self._unsaved_view_told = False
        self.properties = code_edit.CodeEdit(highlight=None, view=self.view.changed(numbers=False))
        self.records = code_edit.CodeEdit(highlight=None, view=self.view.changed(numbers=False))
        self.text = code_edit.CodeEdit(highlight="rpgsa", view=self.view)
        for edit in (self.properties, self.records, self.text):
            edit.setReadOnly(True)
            edit.zoom_requested.connect(self.zoom_text)
        self.kind = QComboBox()
        self.kind.addItems([kind.capitalize() for kind in viewmodel.KINDS])
        self.pick = QComboBox()                              # a number, or a name from System.json (type to narrow it)
        self.pick.setEditable(True)
        self.pick.setMinimumWidth(260)
        self.pick.completer().setFilterMode(Qt.MatchFlag.MatchContains)
        self.pick.completer().setCompletionMode(QCompleter.CompletionMode.PopupCompletion)   # a list to choose from
        self.pick.setPlaceholderText("a number or a name")
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search the tree: type a word, then press Enter or Search (files, maps, events, pages)")
        self.search.setClearButtonEnabled(True)
        self.search_button = QPushButton("Search")
        self.search_button.setAutoDefault(False)
        self.find_button = QPushButton("Find where used")
        self.new_number = QLineEdit()                        # the number to give it
        self.new_number.setPlaceholderText("new number")
        self.new_number.setMaximumWidth(110)
        self.change_button = QPushButton("Preview change…")
        self.uses = QListWidget()
        self.uses_heading = QLabel(USES_HELP)
        self.uses_notes = QLabel("")
        self.uses_notes.setWordWrap(True)
        self._found: tuple = ()
        self._page = None                                    # viewmodel.PageText of the selected page, or None
        self.edit_text_button = QPushButton("Edit text of this page…")
        self.edit_text_button.setEnabled(False)
        self.help = QLabel(EMPTY_HELP)
        self.help.setAlignment(Qt.AlignmentFlag.AlignCenter)

        panes = QSplitter(Qt.Orientation.Horizontal)
        panes.addWidget(self._titled("Records, as the file has them", self.records))
        text_box = QWidget()
        text_layout = QVBoxLayout(text_box)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_head = QHBoxLayout()
        text_head.addWidget(QLabel("Text, as print writes it"))
        text_head.addStretch(1)
        text_head.addWidget(self.edit_text_button)
        text_layout.addLayout(text_head)
        text_layout.addWidget(self.text)
        panes.addWidget(text_box)
        right = QSplitter(Qt.Orientation.Vertical)
        right.addWidget(self._titled("Properties", self.properties))
        right.addWidget(panes)
        right.setSizes([140, 640])
        finder = QWidget()
        bar = QHBoxLayout()
        bar.addWidget(self.kind)
        bar.addWidget(self.pick, 1)
        bar.addWidget(self.find_button)
        bar.addWidget(QLabel("  give it the number"))
        bar.addWidget(self.new_number)
        bar.addWidget(self.change_button)
        bar.addStretch(1)
        finder_layout = QVBoxLayout(finder)
        finder_layout.setContentsMargins(0, 0, 0, 0)
        finder_layout.addLayout(bar)
        finder_layout.addWidget(self.uses_heading)
        finder_layout.addWidget(self.uses)
        finder_layout.addWidget(self.uses_notes)
        left = QSplitter(Qt.Orientation.Vertical)
        top = QWidget()
        top_layout = QVBoxLayout(top)
        top_layout.setContentsMargins(0, 0, 0, 0)
        search_row = QHBoxLayout()
        search_row.setContentsMargins(0, 0, 0, 0)
        search_row.addWidget(self.search, 1)
        search_row.addWidget(self.search_button)
        top_layout.addLayout(search_row)
        top_layout.addWidget(self.tree)
        left.addWidget(top)
        left.addWidget(finder)
        left.setSizes([520, 280])
        main = QSplitter(Qt.Orientation.Horizontal)
        main.addWidget(left)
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
        edit_menu = self.menuBar().addMenu("Edit")
        self.edit_text_action = QAction("Edit text of this page…", self)
        self.edit_text_action.setEnabled(False)
        self.edit_text_action.triggered.connect(self.edit_text)
        edit_menu.addAction(self.edit_text_action)
        several_action = QAction("Edit text of several files…", self)
        several_action.triggered.connect(self.edit_several_files)
        edit_menu.addAction(several_action)
        replace_action = QAction("Find and replace in the whole project…", self)
        replace_action.triggered.connect(self.find_and_replace)
        edit_menu.addAction(replace_action)
        view_menu = self.menuBar().addMenu("View")
        collapse_action = QAction("Collapse all rows of the tree", self)     # what a search opened stays open otherwise
        collapse_action.triggered.connect(self.collapse_all)
        view_menu.addAction(collapse_action)
        view_menu.addSeparator()
        colours = view_menu.addMenu("Colours of the text")
        self.theme_actions = {}
        group = QActionGroup(self)
        for choice, label in (("auto", "Like the desktop"), ("light", "Light"), ("dark", "Dark")):
            action = QAction(label, self, checkable=True)
            action.setChecked(choice == self.view.theme)
            action.triggered.connect(lambda _checked=False, c=choice: self.set_view(theme=c))
            group.addAction(action)
            colours.addAction(action)
            self.theme_actions[choice] = action
        self.wrap_action = QAction("Wrap long lines", self, checkable=True)
        self.wrap_action.setChecked(self.view.wrap)
        self.wrap_action.triggered.connect(lambda on=False: self.set_view(wrap=bool(on)))
        self.numbers_action = QAction("Line numbers", self, checkable=True)
        self.numbers_action.setChecked(self.view.numbers)
        self.numbers_action.triggered.connect(lambda on=False: self.set_view(numbers=bool(on)))
        font_action = QAction("Font of the text…", self)
        font_action.triggered.connect(self.choose_font)
        bigger = QAction("Bigger text", self)
        bigger.setShortcut(QKeySequence.StandardKey.ZoomIn)
        bigger.triggered.connect(lambda: self.zoom_text(1))
        smaller = QAction("Smaller text", self)
        smaller.setShortcut(QKeySequence.StandardKey.ZoomOut)
        smaller.triggered.connect(lambda: self.zoom_text(-1))
        normal = QAction("Normal size of the text", self)
        normal.setShortcut(QKeySequence("Ctrl+0"))
        normal.triggered.connect(lambda: self.zoom_text(0))
        for action in (self.wrap_action, self.numbers_action):
            view_menu.addAction(action)
        for action in (font_action, bigger, smaller, normal):
            view_menu.addAction(action)
        choose_editor_action = QAction("Choose your own editor…", self)
        choose_editor_action.triggered.connect(self.choose_editor)
        edit_menu.addAction(choose_editor_action)
        edit_menu.addSeparator()                              # the editing tools above, what was written below
        backups_action = QAction("Undo and backups…", self)   # no shortcut: it writes to the project
        backups_action.triggered.connect(self.undo_and_backups)
        edit_menu.addAction(backups_action)
        self.statusBar().showMessage("No project open.")

        self.tree.itemExpanded.connect(self._expanded)
        self.tree.currentItemChanged.connect(self._selected)
        self.find_button.clicked.connect(self.find_uses)
        self.change_button.clicked.connect(self.change_number)
        self.edit_text_button.clicked.connect(self.edit_text)
        self.new_number.returnPressed.connect(self.change_number)
        self.pick.lineEdit().returnPressed.connect(self.find_uses)
        self.kind.currentIndexChanged.connect(self._fill_choices)
        self.search.textChanged.connect(self._search_typed)      # an emptied box shows everything again
        self.search.returnPressed.connect(self.run_search)       # a word is searched when asked, not at each letter
        self.search_button.clicked.connect(self.run_search)
        self.uses.currentRowChanged.connect(self._jump)
        self.uses.itemClicked.connect(lambda item: self._jump(self.uses.row(item)))     # also the row already chosen

    @staticmethod
    def _titled(title: str, widget: QWidget) -> QWidget:
        box = QWidget()
        layout = QVBoxLayout(box)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(QLabel(title))
        layout.addWidget(widget)
        return box

    def _run_long(self, title: str, work, writes: bool = False):
        """Run `work(progress)` off the screen thread with a progress dialog; one place to replace in tests."""
        from rpg_story_window.progress_dialog import run_with_progress
        return run_with_progress(self, title, work, writes)

    @staticmethod
    def _dispose(dialog) -> None:
        """Give a finished dialog back to Qt: closing a dialog only hides it, and its parent (this window) would keep
        its texts and editors for good. Read what you need from it first."""
        later = getattr(dialog, "deleteLater", None)
        if callable(later):
            later()

    def _run_dialog(self, dialog) -> bool:                    # one place to replace in tests
        return dialog.exec() == QDialog.DialogCode.Accepted

    def _confirm(self, title: str, text: str) -> bool:
        answer = QMessageBox.question(self, title, text)
        return answer == QMessageBox.StandardButton.Yes

    def _inform(self, title: str, text: str) -> None:
        QMessageBox.information(self, title, text)
