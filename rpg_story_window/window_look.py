"""How the window looks and the person's own editor: theme, font, zoom, the program for editing text.

A part of `MainWindow` (see `window.py`): its methods use `self` as the window."""
from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QFileDialog)

from rpg_story_window import code_edit, external_editor, settings, viewmodel, viewsettings


class LookMixin:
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
