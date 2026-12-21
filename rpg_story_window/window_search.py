"""Finding things: the search box above the tree, Collapse all, where a switch or variable is used, jumping to a place.

A part of `MainWindow` (see `window.py`): its methods use `self` as the window."""
from __future__ import annotations

from PySide6.QtWidgets import QListWidgetItem

from rpg_story_window import viewmodel


class SearchMixin:
    _applied_search = ""                                      # the word the tree is filtered by (the box may hold another)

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
