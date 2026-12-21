"""Changing the project: a number, the text of a page or of several files, find and replace, Undo and backups.

A part of `MainWindow` (see `window.py`): its methods use `self` as the window."""
from __future__ import annotations

import dataclasses

from PySide6.QtWidgets import QDialog

from rpg_story_adjuster.project import ProjectError
from rpg_story_window import viewmodel
from rpg_story_window.backups_dialog import BackupsDialog
from rpg_story_window.change_dialog import ChangeDialog
from rpg_story_window.files_dialog import FilesDialog
from rpg_story_window.search_dialog import SearchDialog
from rpg_story_window.multi_text_dialog import MultiTextDialog


class EditingMixin:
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
