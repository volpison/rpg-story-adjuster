"""The window: a tree of the project on the left, the inspector on the right. Read-only.

Needs PySide6. All it decides is how things look; what they are comes from `viewmodel.py`. Select a command and
the right side shows the records of its list (as the file has them) and the text of its list, with the selected
command's records and lines marked, together."""
from __future__ import annotations

import dataclasses

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QFontDatabase, QKeySequence, QTextCursor, QTextFormat
from PySide6.QtWidgets import (QComboBox, QCompleter, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QPushButton,
                               QSplitter, QTextEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from rpg_story_adjuster.project import ProjectError
from rpg_story_window import code_edit, external_editor, settings, viewmodel, viewsettings
from rpg_story_window.backups_dialog import BackupsDialog
from rpg_story_window.change_dialog import ChangeDialog
from rpg_story_window.files_dialog import FilesDialog
from rpg_story_window.search_dialog import SearchDialog
from rpg_story_window.multi_text_dialog import MultiTextDialog

EMPTY_HELP = ("Open a project folder with File → Open project… (the folder with the game, or its data folder).\n"
              "Browsing, searching and previews only read. Only Apply and putting back a change from Edit → Undo and backups write to the project, "
              "after asking.")


USES_HELP = "Choose a switch or variable and its number, then Find where used."


class MainWindow(QMainWindow):
    _applied_search = ""                                      # the word the tree is filtered by (the box may hold another)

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

    # ---------------------------------------------------------------- opening
    def choose_project(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Open a project folder")
        if folder:
            self.open_project(folder)

    def open_project(self, path, keep_place: bool = False) -> bool:
        """Read the project and fill the tree. `keep_place`: after a change to the project that is open, open the
        same rows again and select the row that was selected, so the person is not taken back to the top."""
        place = self._place() if keep_place and self.loaded is not None else None
        try:
            loaded = self._run_long("Opening the project", lambda progress: viewmodel.load(path, self.loaded, progress))
        except ProjectError as e:
            QMessageBox.warning(self, "Cannot open this project", str(e))
            return False
        self.loaded = loaded
        self._printed, self._last_search = None, None            # the texts and the search belong to what was read
        self.tree.clear()
        self._nodes.clear()
        self._trails.clear()
        self._clear_inspector()
        self._clear_uses()
        self.search.clear()
        self._fill_choices()
        if loaded.empty:
            self._main.setVisible(False)
            self.help.setVisible(True)
            self.help.setText("There are no events with commands in this project yet.\n"
                              "Add an event with at least one command in RPG Maker MZ, save, and open it again.")
        else:
            self.help.setVisible(False)
            self._main.setVisible(True)
            self._fill(self.tree.invisibleRootItem(), loaded.tree)
            if place is not None:
                self._restore_place(place)
        problems = len(loaded.problems)
        self.statusBar().showMessage(f"{loaded.folder}" + (f"  ·  {problems} problem(s): {loaded.problems[0]}"
                                                           if problems else ""))
        self.setWindowTitle(f"RPG Story Adjuster — {loaded.folder}")
        return True

    # ---------------------------------------------------------------- the tree
    def _fill(self, parent: QTreeWidgetItem, nodes, trail: tuple = ()) -> None:
        twins: dict = {}
        for node in nodes:
            item = QTreeWidgetItem([viewmodel.title_of(node, self.loaded.maps if self.loaded else None), node.summary])
            key = self._next_key
            self._next_key += 1
            self._nodes[key] = node
            item.setData(0, Qt.ItemDataRole.UserRole, key)
            address = viewmodel.place_key(node)
            twins[address] = twins.get(address, 0) + 1
            if twins[address] > 1:                                # two rows of one parent that look alike: tell them apart
                address += (twins[address],)
            here = trail + (address,)
            self._trails[key] = here                              # where the row is, in terms that survive a reload
            parent.addChild(item)
            if node.children:
                self._fill(item, node.children, here)
            elif node.expandable:
                item.addChild(QTreeWidgetItem(["…"]))      # replaced with the commands when it is opened
                item.setData(1, Qt.ItemDataRole.UserRole, "lazy")

    def _trail_of(self, item) -> tuple:
        """The address of a row (`()` for a row that is not one of the project's, such as the placeholder)."""
        key = item.data(0, Qt.ItemDataRole.UserRole)
        return self._trails.get(key, ()) if key is not None else ()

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
            self._fill(item, viewmodel.children(self.loaded, node), self._trail_of(item))

    # ---------------------------------------------------------------- keeping the place after a change
    def _place(self):
        """Which rows are open and which one is selected, as addresses that mean the same after the project is read
        again (`viewmodel.place_key`), plus what was typed in the search box."""
        opened, read = [], []

        def walk(item):
            for i in range(item.childCount()):
                child = item.child(i)
                trail = self._trail_of(child)
                if trail and child.isExpanded():
                    opened.append(trail)
                node = self._node_of(child)
                if trail and node is not None and node.expandable and child.data(1, Qt.ItemDataRole.UserRole) != "lazy":
                    read.append(trail)                        # a page whose commands were read (open or closed again)
                walk(child)
        walk(self.tree.invisibleRootItem())
        current = self.tree.currentItem()
        selected = self._trail_of(current) if current is not None else None
        typed = self.search.text()
        return opened, selected, typed if isinstance(typed, str) else "", read, self._applied_search

    def _close_rows_except(self, keep: set) -> None:
        def walk(item):
            for i in range(item.childCount()):
                child = item.child(i)
                if child.isExpanded() and self._trail_of(child) not in keep:
                    self.tree.collapseItem(child)
                walk(child)
        walk(self.tree.invisibleRootItem())

    def _row_at(self, trail: tuple):
        """The row with this address and how many of its steps were found (rows are read from the project as they
        are opened: a row whose steps cannot all be found is the deepest one that can)."""
        item, found = self.tree.invisibleRootItem(), 0
        for depth in range(1, len(trail) + 1):
            if item is not self.tree.invisibleRootItem():
                self._expanded(item)                          # read its commands now if that was not done yet
            match = next((item.child(i) for i in range(item.childCount())
                          if self._trail_of(item.child(i)) == trail[:depth]), None)
            if match is None:
                break
            item, found = match, depth
        return item, found

    def _restore_place(self, place) -> None:
        opened, selected, typed, read, *rest = place
        applied = rest[0] if rest else ""                     # the word that was searched, which may differ from the box
        for trail in sorted(read, key=len):                   # the search looks at the commands that were read:
            item, found = self._row_at(trail)                 # read those pages again before it runs
            if found == len(trail):
                self._expanded(item)
        for trail in sorted(opened, key=len):
            item, found = self._row_at(trail)
            if found == len(trail):
                self._expanded(item)
                self.tree.expandItem(item)
        item, found = self._row_at(selected) if selected else (None, 0)    # reads the page of the selected row first,
        if typed:
            self.search.setText(typed)                        # so that the search sees its commands, and opens what matches
            if applied:
                self._filter_tree(applied)                    # what was typed after the last search is not searched
        if found:
            self.tree.setCurrentItem(item)
            self.tree.scrollToItem(item)                      # ... and Qt opens every row above the selected one,
        self._close_rows_except(set(opened))                  # so close what was not open before the change

    # ---------------------------------------------------------------- the inspector
    def _clear_inspector(self) -> None:
        for edit in (self.properties, self.records, self.text):
            edit.clear()
            edit.setExtraSelections([])
        self._set_page(None)

    def _set_page(self, page) -> None:
        """The page whose text can be edited now (None: nothing selected that can be)."""
        self._page = page
        label = f"Edit text of this {page.scope}…" if page is not None else "Edit text of this page…"
        for control in (self.edit_text_button, self.edit_text_action):
            control.setEnabled(page is not None)
            control.setText(label)

    def _selected(self, current, previous) -> None:
        self._clear_inspector()
        node = self._node_of(current) if current is not None else None
        if node is None or self.loaded is None:
            return
        info = viewmodel.details(self.loaded, node)
        self.properties.setPlainText("\n".join(f"{name}: {value}" for name, value in info.properties))
        self._set_page(viewmodel.text_to_edit(self.loaded, node))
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

    # ---------------------------------------------------------------- where a switch or variable is used
    def _clear_uses(self) -> None:
        self._found = ()
        self.uses.clear()
        self.uses_heading.setText(USES_HELP)
        self.uses_notes.setText("")

    # ---------------------------------------------------------------- change a number, undo
    def change_number(self) -> None:
        """Preview giving the chosen switch or variable the new number; apply it if the person says so."""
        if self.loaded is None:
            return
        kind = viewmodel.KINDS[self.kind.currentIndex()]
        old = viewmodel.parse_pick(self.pick.currentText())
        new = viewmodel.parse_number(self.new_number.text())
        if old is None or new is None:
            self.statusBar().showMessage("Choose the switch or variable above, and type the new number "
                                         "(a whole number, 1 or more).")
            return
        try:
            loaded = self.loaded
            preview = self._run_long("Preparing the preview", lambda progress: viewmodel.preview_change(
                loaded.folder, kind, old, new, loaded, progress))
        except ProjectError as e:
            self._inform("Cannot read the project", str(e))
            return
        dialog = ChangeDialog(preview, self, view=self.view, on_view=self.set_view)
        accepted = self._run_dialog(dialog)
        confirmed = dialog.confirmed                            # read here: the worker touches no widget
        self._dispose(dialog)
        if not accepted or not preview.can_apply:
            self.statusBar().showMessage("Nothing was changed.")
            return
        outcome = self._run_long("Changing the project",
                                 lambda progress: viewmodel.apply_change(preview, confirmed, progress), writes=True)
        self._inform("Changed" if outcome.ok else "The change failed", "\n".join(outcome.lines))
        self.open_project(str(self.loaded.folder), keep_place=True)   # what is on disk now
        self.statusBar().showMessage(outcome.lines[0] if outcome.lines else "")

    def edit_text(self) -> None:
        """Edit the text of the selected page; preview what it would change; apply it if the person says so. The
        text stays in the editor until it is applied or closed, also when a preview is refused."""
        if self.loaded is None or self._page is None:
            return
        page, text = self._page, self._page.text
        folder = self.loaded.folder
        while True:
            text = self._run_text_editor(page, text)
            if text is None:
                self.statusBar().showMessage("Nothing was changed.")
                return
            try:
                preview = self._run_long("Checking your text", lambda progress, edited=text: viewmodel.preview_text_change(
                    folder, page.file, edited, progress))
            except ProjectError as e:
                self._inform("Cannot read the project", str(e))
                continue
            dialog = ChangeDialog(preview, self, view=self.view, on_view=self.set_view)
            accepted = self._run_dialog(dialog)
            self._dispose(dialog)
            if not accepted or not preview.can_apply:
                continue                                          # back to the editor, with the text as it was
            outcome = self._run_long("Changing the project",
                                     lambda progress: viewmodel.apply_text_change(preview, progress), writes=True)
            self._inform("Changed" if outcome.ok else "The change failed", "\n".join(outcome.lines))
            self.open_project(str(folder), keep_place=True)       # what is on disk now
            if outcome.ok:
                self.statusBar().showMessage(outcome.lines[0] if outcome.lines else "")
                return

    def edit_several_files(self) -> None:
        """Pick files, edit their text in one window (a tab each), preview it all at once, apply it as one change."""
        if self.loaded is None:
            return
        files = viewmodel.files_with_text(self.loaded)
        if not files:
            self._inform("Nothing to edit", "This project has no event files with commands.")
            return
        current_page = self._page.file if self._page is not None else ""
        chooser = FilesDialog(files, self, preselected=(current_page,))
        accepted = self._run_dialog(chooser)
        chosen = chooser.chosen
        self._dispose(chooser)
        if not accepted or not chosen:
            return
        texts = viewmodel.texts_of_files(self.loaded, chosen)
        self._run_long("Printing the text", lambda progress: [t.text for t in texts])      # each is printed once, here
        folder = self.loaded.folder
        typed = {t.file: t.text for t in texts}
        while True:
            edited = self._run_texts_editor(texts, typed)
            if edited is None:
                self.statusBar().showMessage("Nothing was changed.")
                return
            typed = edited
            try:
                preview = self._run_long("Checking your text", lambda progress, now=edited: viewmodel.preview_texts_change(
                    folder, now, progress))
            except ProjectError as e:
                self._inform("Cannot read the project", str(e))
                continue
            dialog = ChangeDialog(preview, self, view=self.view, on_view=self.set_view)
            accepted = self._run_dialog(dialog)
            self._dispose(dialog)
            if not accepted or not preview.can_apply:
                continue                                          # back to the tabs, with the text as it was
            outcome = self._run_long("Changing the project",
                                     lambda progress: viewmodel.apply_text_change(preview, progress), writes=True)
            self._inform("Changed" if outcome.ok else "The change failed", "\n".join(outcome.lines))
            self.open_project(str(folder), keep_place=True)       # what is on disk now
            if outcome.ok:
                self.statusBar().showMessage(outcome.lines[0] if outcome.lines else "")
                return

    def find_and_replace(self) -> None:
        """Find a word in the text of every file, choose the places, preview the replacement, apply it as one change."""
        if self.loaded is None or self.loaded.empty:
            self._inform("Nothing to search", "This project has no event text yet. Open a project with events first.")
            return
        folder = self.loaded.folder
        if self._printed is None or self._printed[0] is not self.loaded:      # printed once for each reading of the project
            printed = self._run_long("Printing the text", lambda progress: viewmodel.printed_texts(self.loaded, progress))
            self._printed = (self.loaded, printed)
        texts = self._printed[1]
        request = self._last_search                              # the search as it was left, if it was
        while True:
            dialog = SearchDialog(texts, self, request=request)
            accepted = self._run_dialog(dialog)
            request, place, state = dialog.request, dialog.place, dialog.state
            self._dispose(dialog)
            if state is not None:                                # an empty word clears what was kept
                self._last_search = state if state.needle else None
            if place is not None:
                self._show_place(place)
                return
            if not accepted or request is None:
                self.statusBar().showMessage("Nothing was changed.")
                return
            try:
                changed = viewmodel.replaced_texts(texts, request)
                preview = self._run_long("Checking the replacement", lambda progress, now=changed: viewmodel.preview_texts_change(
                    folder, now, progress))
                preview = dataclasses.replace(preview, lines=viewmodel.replace_summary(texts, request, preview.plan) + preview.lines)
            except ProjectError as e:
                self._inform("Cannot replace", str(e))
                continue
            dialog = ChangeDialog(preview, self, view=self.view, on_view=self.set_view)
            accepted = self._run_dialog(dialog)
            self._dispose(dialog)
            if not accepted or not preview.can_apply:
                continue                                          # back to the search, as it was
            outcome = self._run_long("Changing the project",
                                     lambda progress: viewmodel.apply_text_change(preview, progress), writes=True)
            self._inform("Changed" if outcome.ok else "The change failed", "\n".join(outcome.lines))
            self.open_project(str(folder), keep_place=True)       # what is on disk now: the texts and the search of
            if outcome.ok:                                        # this loop belong to the reading before, so it ends
                self.statusBar().showMessage(outcome.lines[0] if outcome.lines else "")
            return

    def _run_texts_editor(self, texts, typed: dict):
        """Show the tabs; the texts to preview ({file: text}), or None when it was closed. One place to replace in tests."""
        dialog = MultiTextDialog(texts, self, view=self.view, on_view=self.set_view, current=typed,
                                 external=self._external_hooks_for_files())
        edited = dialog.edited if dialog.exec() == QDialog.DialogCode.Accepted else None
        self._dispose(dialog)
        return edited

    def _run_text_editor(self, page, text: str):
        """Show the editor; the text to preview, or None when it was closed. One place to replace in tests."""
        from rpg_story_window.text_dialog import TextEditDialog
        dialog = TextEditDialog(page.title, text, self, original=page.text, external=self._external_hooks(),
                                view=self.view, on_view=self.set_view)
        edited = dialog.edited if dialog.exec() == QDialog.DialogCode.Accepted else None
        self._dispose(dialog)
        return edited

    @property
    def theme_choice(self) -> str:
        return self.view.theme

    def set_view(self, **changes) -> viewsettings.View:
        """Change how text is shown (theme, font_family, font_size, wrap, numbers): the panes, the menu and the
        settings file follow. Returns the view now in force. A bad value changes nothing."""
        before, after = self.view, self.view.changed(**changes)
        if after == before:
            return before
        self.view = after
        self.text.apply_view(after)
        for pane in (self.properties, self.records):
            pane.apply_view(after.changed(numbers=False))
        self.theme_actions[after.theme].setChecked(True)
        self.wrap_action.setChecked(after.wrap)
        self.numbers_action.setChecked(after.numbers)
        if not viewsettings.remember(before, after) and not self._unsaved_view_told:
            self._unsaved_view_told = True                    # once per run: zooming would ask at every step
            self._inform("Not remembered", "The change is made for now, but the choice could not be saved, so the "
                                           "next start uses the earlier one. "
                         + (settings.refusal() or "The settings file could not be written."))
        return after

    def set_theme(self, choice: str) -> None:
        self.set_view(theme=choice)

    def zoom_text(self, step: int) -> None:
        """Bigger (+1), smaller (-1) or the system's size (0)."""
        if step == 0:
            self.set_view(font_size=0)
        else:
            self.set_view(font_size=viewsettings.zoomed(self.view.font_size, step, code_edit.system_point_size()))

    def choose_font(self) -> None:
        from rpg_story_window.view_bar import FontDialog
        dialog = FontDialog(self.view, self)
        choice = dialog.choice() if dialog.exec() == QDialog.DialogCode.Accepted else None
        self._dispose(dialog)
        if choice is not None:
            self.set_view(**choice)

    def _external_hooks(self):
        """What the text editor needs to hand the text to the person's own program."""
        from rpg_story_window.text_dialog import ExternalHooks
        folder = self.loaded.folder if self.loaded is not None else None
        return ExternalHooks(
            choose_editor=lambda: self.choose_editor(only_if_missing=True),
            start=lambda text: external_editor.Session.start(
                self._page.title, text, refuse_temp_inside=lambda: viewmodel.refuse_temp_inside(folder)),
            launch=self._launch_editor, inform=self._inform)

    def _external_hooks_for_files(self):
        """The same for several files: the scratch files are in one folder and the program is started with all of them."""
        from rpg_story_window.text_dialog import ExternalHooks
        folder = self.loaded.folder if self.loaded is not None else None
        return ExternalHooks(
            choose_editor=lambda: self.choose_editor(only_if_missing=True),
            start=lambda texts: external_editor.MultiSession.start(
                texts, refuse_temp_inside=lambda: viewmodel.refuse_temp_inside(folder)),
            launch=self._launch_editor, inform=self._inform)

    def choose_editor(self, only_if_missing: bool = False):
        """The program to open page text in. Asks once and remembers it; the person can change it in the Edit menu."""
        current = str(settings.get("external_editor", "") or "")
        if only_if_missing and current and not external_editor.editor_problem(current):
            return current
        chosen = self._ask_editor(current)
        if not chosen:
            return current if only_if_missing and current and not external_editor.editor_problem(current) else None
        problem = external_editor.editor_problem(chosen)
        if problem:
            self._inform("Cannot use this program", problem)
            return None
        if not settings.put("external_editor", chosen):
            why = settings.refusal() or "The settings file could not be written."
            self._inform("Not remembered", "The program works now, but its choice could not be saved, so you will "
                                           "be asked again next time. " + why)
        return chosen

    def _ask_editor(self, current: str) -> str:
        """Pick the program (a file dialog); one place to replace in tests."""
        from PySide6.QtWidgets import QInputDialog
        found = external_editor.known_editors()
        other = "Another program…"
        names = [f"{name}  ({path})" for name, path in found] + [other]
        if found:
            picked, ok = QInputDialog.getItem(self, "Edit in your own editor", "Open the text in:", names, 0, False)
            if not ok:
                return ""
            if picked != other:
                return found[names.index(picked)][1]
        path, _ = QFileDialog.getOpenFileName(self, "Choose the program to edit text in", current,
                                              "Programs (*.exe);;All files (*)")
        return path

    def _launch_editor(self, editor: str, path) -> str:
        """Start the program on the scratch file (or files: a list); "" when it started, else a sentence. Replaced in tests."""
        from PySide6.QtCore import QProcess
        command = external_editor.command(editor, *(path if isinstance(path, (list, tuple)) else [path]))
        started = QProcess.startDetached(command[0], command[1:])
        if started is True or (isinstance(started, tuple) and started[0]):
            return ""
        return f"{editor} could not be started. Choose it again in Edit, Choose your own editor…."

    def undo_and_backups(self) -> None:
        """The list of every change in the backups, the newest one that can be put back selected; the change chosen
        there is put back after asking. (To undo the last change: open it and press the button.)"""
        if self.loaded is None:
            return
        folder = self.loaded.folder                          # read here: the worker touches no widget
        listing = self._run_long("Reading the backups", lambda progress: viewmodel.backup_rows(folder))
        if listing.problem:
            self._inform("Cannot read the backups", listing.problem)
            return
        if not listing.rows:
            self._inform("No backups yet", "This program has not changed this project yet, so there is nothing to put back.")
            return
        dialog = BackupsDialog(listing.rows, self)
        accepted = self._run_dialog(dialog)
        row = dialog.chosen
        self._dispose(dialog)
        if not accepted or row is None:
            return
        self._put_back("Undo and backups", f"the change from {row.when} ({row.what})", row.operation,
                       "Putting the change back")

    def _put_back(self, title: str, what: str, operation: str, busy: str) -> None:
        if not self._confirm(title,
                             f"Put back the files of {what} from its backup?\n\n"
                             "Close RPG Maker MZ first. Files that the change did not touch stay as they are."):
            return
        folder = self.loaded.folder
        outcome = self._run_long(busy, lambda progress: viewmodel.undo_last(folder, operation, progress), writes=True)
        self._inform("Undone" if outcome.ok else "Undo did not finish", "\n".join(outcome.lines))
        self.open_project(str(self.loaded.folder), keep_place=True)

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

    def _fill_choices(self, *_) -> None:
        """The named switches or variables of the project in the picker (what was typed is cleared)."""
        self.pick.clear()
        if self.loaded is not None:
            self.pick.addItems(viewmodel.choices(self.loaded, viewmodel.KINDS[self.kind.currentIndex()]))
        self.pick.setCurrentIndex(-1)
        self.pick.clearEditText()

    def _search_typed(self, text: str) -> None:
        """The box changed: nothing is searched while the person types (a word such as "power" would show half the
        project at "p"), but an emptied box, or the box's own × button, shows every row again."""
        if not text.strip():
            self._filter_tree("")

    def collapse_all(self) -> None:
        """View, Collapse all rows of the tree: every file and event closed again. Nothing is lost: the selected row
        stays selected (it shows again when its rows are opened) and the search box is left as it is."""
        def close(item) -> None:                              # row by row: QTreeView.collapseAll only knows the rows laid out
            for position in range(item.childCount()):
                child = item.child(position)
                if child.isExpanded():
                    child.setExpanded(False)
                close(child)
        close(self.tree.invisibleRootItem())                  # (no scrolling to the selected row: that would open its rows)

    def run_search(self) -> None:
        """Enter in the box, or the Search button."""
        self._filter_tree(self.search.text())

    def _filter_tree(self, text: str) -> None:
        """Show only the rows whose title has `text` in it, and the rows above them. Commands count once their
        page has been opened."""
        self._applied_search = text                           # kept apart from the box: the box may hold a word not yet searched
        needle = text.strip().lower()
        root = self.tree.invisibleRootItem()
        for i in range(root.childCount()):
            self._filter_item(root.child(i), needle)

    def _filter_item(self, item, needle: str, inside_match: bool = False) -> tuple:
        """(stays, matches): `stays` when its title matches, it is inside a row that matches, or a row below it
        matches; `matches` when its title or a title below it matches. Only a real match below makes a row open
        (a row inside a matching one is shown but not opened: its commands are read when the person opens it)."""
        own = not needle or needle in item.text(0).lower()
        real_below = False
        any_below = False
        for i in range(item.childCount()):
            stays, matches = self._filter_item(item.child(i), needle, inside_match or own)
            any_below = any_below or stays
            real_below = real_below or matches
        visible = inside_match or own or any_below
        item.setHidden(not visible)
        if needle and real_below and not own:
            self.tree.expandItem(item)                       # a row below really matched: show it
        return visible, own or real_below

    def find_uses(self) -> None:
        if self.loaded is None:
            return
        kind = viewmodel.KINDS[self.kind.currentIndex()]
        number = viewmodel.parse_pick(self.pick.currentText())
        if number is None:
            self.statusBar().showMessage("Type the number of a switch or variable, or pick one from the list.")
            return
        found = viewmodel.find_uses(self.loaded, kind, number)
        self.uses.clear()
        self._found = found.uses
        self.uses_heading.setText(found.heading)
        self.uses_notes.setText("\n".join(found.notes))
        for use in found.uses:
            self.uses.addItem(QListWidgetItem(use.text))
        self.statusBar().showMessage("Click a row to see it in the tree." if found.uses else found.heading)

    def _show_place(self, match) -> None:
        """Select the page (or common event) of a found place in the tree."""
        route = viewmodel.locate_place(self.loaded, match.file, match.owner, match.page, match.owner_slot, match.page_slot)
        if route is None:
            self.statusBar().showMessage(f"{match.file}: {match.where} is not shown in the tree. "
                                         "The project may have changed since the search.")
            return
        self._select_route(route)
        exact = len(route) == (3 if match.page else 2)            # a page that is gone leaves the event selected
        shown = f"{match.file} · {match.where}" if exact else \
            f"{match.file} · {match.where.split(' · ')[0]} (its page {match.page} is not there any more)"
        self.statusBar().showMessage(f"Showing {shown}. "
                                     "Edit → Find and replace in the whole project… opens your search again.")

    def _select_route(self, route) -> None:
        item = self.tree.invisibleRootItem()
        for position in route:
            if item is not self.tree.invisibleRootItem():
                self._expanded(item)                          # fills the commands of a page that was not opened yet
                self.tree.expandItem(item)
            item = item.child(position)
        self.tree.setCurrentItem(item)
        if self._hidden(item) and self.search.text():
            self.search.clear()                               # the box above the tree hides rows: show them all
            self.tree.setCurrentItem(item)
        self.tree.scrollToItem(item)

    @staticmethod
    def _hidden(item) -> bool:
        while item is not None:
            if item.isHidden():
                return True
            item = item.parent()
        return False

    def _jump(self, row: int) -> None:
        """Show the use of row `row` in the tree: open the page, select the command."""
        if row < 0 or row >= len(self._found) or self.loaded is None:
            return
        use = self._found[row]
        route = viewmodel.locate(self.loaded, use.file, use.path)
        if route is None:
            self.statusBar().showMessage(f"{use.file}: this place is not shown in the tree (it has no commands).")
            return
        self._select_route(route)
