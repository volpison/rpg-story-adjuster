"""The tree on the left: opening a project, filling the rows, remembering a place, showing what is selected.

A part of `MainWindow` (see `window.py`): its methods use `self` as the window."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QTextCursor, QTextFormat
from PySide6.QtWidgets import (QFileDialog, QMessageBox, QPlainTextEdit, QTextEdit, QTreeWidgetItem)

from rpg_story_adjuster.project import ProjectError
from rpg_story_window import viewmodel

EMPTY_HELP = ("Open a project folder with File → Open project… (the folder with the game, or its data folder).\n"
              "Browsing, searching and previews only read. Only Apply and putting back a change from Edit → Undo and backups write to the project, "
              "after asking.")


USES_HELP = "Choose a switch or variable and its number, then Find where used."


class TreeMixin:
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
