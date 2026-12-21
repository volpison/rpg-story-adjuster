"""Steps about changing a project: the preview dialog, the progress runner, a number, a page, the list of backups, find and replace.

Each function is one step of `python -m rpg_story_window.smoke_test_qt`, in the order that file runs them; `ctx` holds
what the steps share (see `harness.Context`)."""
from __future__ import annotations

from pathlib import Path

from rpg_story_window.smoke_steps.harness import pump, step, undo_newest, walk_items


def preview_dialog(ctx):
    args = ctx.args
    folder = ctx.folder
    project_data = ctx.project_data
    tmp = ctx.tmp
    viewmodel = ctx.viewmodel
    write_project = ctx.write_project
    with step("the preview dialog: enabled only when the plan can be applied (and confirmed)") as s:
        from rpg_story_window.change_dialog import ChangeDialog
        ok = viewmodel.preview_change(folder, "switch", 24 if not args.project else 1, 900)
        dialog = ChangeDialog(ok)
        assert "Plan:" in dialog.text.toPlainText()
        assert dialog.apply_button.isEnabled() == (ok.can_apply and not ok.needs_confirmation)
        if not args.project:
            taken = ChangeDialog(viewmodel.preview_change(folder, "switch", 24, 28))   # 28 is in use
            assert not taken.apply_button.isEnabled()
            assert "cannot be applied" in taken.text.toPlainText()
            from tests.fixtures import command
            data = project_data()
            data["Map001.json"]["events"][1]["pages"][1]["list"] = [command(355, ["$gameSwitches.value(24)"]),
                                                                   command(0, [])]
            scripted = viewmodel.preview_change(write_project(Path(tmp.name) / "scripted", data),
                                                "switch", 24, 900)
            dialog = ChangeDialog(scripted)
            assert scripted.needs_confirmation and not dialog.apply_button.isEnabled()
            dialog.confirm.setChecked(True)
            pump()
            assert dialog.apply_button.isEnabled() and dialog.confirmed
            dialog.confirm.setChecked(False)
            pump()
            assert not dialog.apply_button.isEnabled()
        s.note = "buttons follow the plan"


def progress_runner(ctx):
    win = ctx.win
    with step("the progress runner: result, steps, errors, a dialog for a slow job") as s:
        import threading
        import time as _time
        from rpg_story_window import progress_dialog
        main_thread = threading.get_ident()
        seen = []

        def quick(progress):
            seen.append(threading.get_ident())
            progress("Writing Map012.json", 3, 20)
            return 42
        assert progress_dialog.run_with_progress(win, "Quick", quick) == 42
        assert seen[0] != main_thread, "the work ran on the screen thread"
        assert win.centralWidget().isEnabled() and win.menuBar().isEnabled(), "the window stayed switched off"
        try:
            progress_dialog.run_with_progress(win, "Failing", lambda progress: 1 / 0)
        except ZeroDivisionError:
            pass
        else:
            raise AssertionError("an error in the work was lost")
        assert win.centralWidget().isEnabled() and win.menuBar().isEnabled()
        shown = []
        real_show = progress_dialog.ProgressDialog.show
        progress_dialog.ProgressDialog.show = lambda self: (shown.append(self), real_show(self))[1]
        try:
            def slow(progress):
                for n in range(1, 4):
                    progress(f"Writing Map00{n}.json", n, 3)
                    _time.sleep(0.3)
                return "slow"
            assert progress_dialog.run_with_progress(win, "Slow", slow) == "slow"
            assert shown, "a job of about a second showed no dialog"
            assert shown[0].step.text().startswith("Writing Map00"), shown[0].step.text()
            shown.clear()
            progress_dialog.run_with_progress(win, "Quick again", quick)
            assert not shown, "a quick job flashed a dialog"
        finally:
            progress_dialog.ProgressDialog.show = real_show
        assert "Nothing in your project is changed" in progress_dialog.ProgressDialog("Open", win).note.text()
        assert "backed up first" in progress_dialog.ProgressDialog("Apply", win, True).note.text()
        s.note = "worker thread, 1 dialog for the slow job, none for the quick one"


def change_number_and_undo(ctx):
    folder = ctx.folder
    snapshot = ctx.snapshot
    win = ctx.win
    with step("change a number through the window, then Undo it") as s:
        from rpg_story_adjuster.apply import backups_folder
        before = snapshot()
        shown = []
        win._run_dialog = lambda dialog: (shown.append(dialog), True)[1]
        win._inform = lambda title, text: shown.append((title, text))
        win._confirm = lambda title, text: True
        kept = next((item for item in walk_items(win.tree.invisibleRootItem())
                     if win._node_of(item) is not None and win._node_of(item).kind not in ("file", "owner", "page")
                     and item.parent() is not None and item.parent().isExpanded()), None)
        assert kept is not None, "no open command row to keep: the checks below would be skipped"
        role = 0x0100
        kept_trail = win._trail_of(kept) if kept is not None else None
        opened_before = sorted((win._trail_of(i) for i in walk_items(win.tree.invisibleRootItem()) if i.isExpanded()), key=repr)
        if kept is not None:
            win.tree.setCurrentItem(kept)
            pump()
        win.kind.setCurrentIndex(0)
        win.pick.setEditText("24")
        win.new_number.setText("900")
        win.change_number()
        pump()
        assert shown[-1][0] == "Changed", shown[-1]
        if kept is not None:
            now = win.tree.currentItem()
            assert now is not None and win._trail_of(now) == kept_trail, "the selected row was not kept"
            assert sorted((win._trail_of(i) for i in walk_items(win.tree.invisibleRootItem())
                           if i.isExpanded()), key=repr) == opened_before, "the open rows were not kept"
        assert snapshot() != before, "the change did not reach the files"
        assert backups_folder(Path(folder)).is_dir(), "no backup was made"
        undo_newest(win)
        pump()
        assert shown[-1][0] == "Undone", shown[-1]
        assert snapshot() == before, "Undo did not put every file back"
        assert win.tree.topLevelItemCount() > 0, "the tree was not filled again"


def edit_page_text(ctx):
    snapshot = ctx.snapshot
    viewmodel = ctx.viewmodel
    win = ctx.win
    with step("edit the text of a page: the editor, preview, Apply, Undo") as s:
        from rpg_story_window.text_dialog import TextEditDialog
        page_item = next(item for item in walk_items(win.tree.invisibleRootItem())
                         if (win._node_of(item) is not None and win._node_of(item).kind == "page"
                             and viewmodel.page_text(win.loaded, win._node_of(item)) is not None))
        win.tree.setCurrentItem(None)                          # (the row kept after the Undo above may be a page)
        pump()
        assert not win.edit_text_button.isEnabled(), "enabled before a page is chosen"
        win.tree.setCurrentItem(win.tree.topLevelItem(0))      # a file: all of its text can be edited
        pump()
        assert win.edit_text_button.isEnabled() and "file" in win.edit_text_button.text(), win.edit_text_button.text()
        owner = next(i for i in walk_items(win.tree.invisibleRootItem())   # (the first file, CommonEvents, has none)
                     if win._node_of(i) is not None and win._node_of(i).kind == "owner" and win._node_of(i).children)
        win.tree.setCurrentItem(owner)                         # an event with pages: all its pages
        pump()
        assert "event" in win.edit_text_button.text() and win.edit_text_action.text() == win.edit_text_button.text()
        win.tree.setCurrentItem(page_item)
        pump()
        assert win.edit_text_button.isEnabled() and win.edit_text_action.isEnabled()
        page = win._page
        dialog = TextEditDialog(page.title, page.text, win)
        assert not dialog.changed and dialog.edited == page.text
        asked = []
        dialog.confirm_discard = lambda: (asked.append(1), True)[1]
        dialog.reject()
        assert not asked and dialog.result() == 0, "closing an unchanged editor asked a question"
        dialog = TextEditDialog(page.title, page.text, win)
        dialog.editor.setPlainText(page.text.replace("if variable 4 >= 10", "if variable 4 >= 11"))
        assert dialog.changed
        asked = []
        dialog.confirm_discard = lambda: (asked.append(1), False)[1]
        dialog.reject()
        assert asked and dialog.result() == 0, "closing with changes did not ask, or closed anyway"
        dialog.confirm_discard = lambda: True
        dialog.reject()
        draft = page.text.replace("if variable 4 >= 10", "if variable 4 >= 11")
        back = TextEditDialog(page.title, draft, win, original=page.text)       # the editor coming back
        assert back.changed, "a draft that comes back counts as unchanged"
        before = snapshot()
        shown = []
        win._run_dialog = lambda dialog: (shown.append(dialog), True)[1]
        win._inform = lambda title, text: shown.append((title, text))
        win._confirm = lambda title, text: True
        offered = []
        win._run_text_editor = lambda p, text: (offered.append(text),
                                                text.replace("if variable 4 >= 10", "if variable 4 >= 11"))[1]
        win.edit_text()
        pump()
        assert shown[-1][0] == "Changed", shown[-1]
        assert offered and offered[0] == page.text
        assert snapshot() != before, "the edit did not reach the files"
        undo_newest(win)
        pump()
        assert shown[-1][0] == "Undone", shown[-1]
        assert snapshot() == before, "Undo did not put every file back"


def backups_list(ctx):
    with step("the list of backups: rows, details, the button only for a change that can be put back") as s:
        from rpg_story_window import viewmodel
        from rpg_story_window.backups_dialog import BackupsDialog
        rows = [viewmodel.BackupRow("op2", "2026-12-16 14:03", "switch 900 -> 901", "Applied", ("Map001.json",),
                                    "Changed 1 file: Map001.json. Putting it back restores it.", True, True),
                viewmodel.BackupRow("op1", "2026-12-16 13:00", "switch 24 -> 900", "Applied", ("Map001.json",),
                                    "Map001.json was changed after this change.", False, True)]
        dialog = BackupsDialog(rows)
        assert dialog.tree.topLevelItemCount() == 2 and dialog.current_row() is rows[0]
        assert dialog.put_back_button.isEnabled() and "Putting it back" in dialog.detail.text()
        dialog.tree.setCurrentItem(dialog.items[1])
        assert dialog.current_row() is rows[1] and not dialog.put_back_button.isEnabled()
        assert "changed after" in dialog.detail.text()
        dialog._accept()
        assert dialog.chosen is None, "a change that cannot be put back was chosen"
        dialog.tree.setCurrentItem(dialog.items[0])
        dialog._accept()
        assert dialog.chosen is rows[0] and dialog.result() == dialog.DialogCode.Accepted
        dialog.close()
        put_back = viewmodel.BackupRow("op4", "2026-12-16 15:00", "undo of switch 900 -> 901", "Put back", ("Map001.json",),
                                       "Nothing to put back.", False)
        dialog = BackupsDialog([put_back] + rows)       # a change that was put back is passed over
        assert dialog.current_row() is rows[0] and dialog.put_back_button.isEnabled(), "Undo the last change is not ready"
        dialog.close()
        dialog = BackupsDialog([rows[1], rows[0]])      # the last change is blocked: it is selected, not an older one
        assert dialog.current_row() is rows[1] and not dialog.put_back_button.isEnabled(), "an older change was preselected"
        assert "changed after" in dialog.detail.text()
        dialog.close()
        dialog = BackupsDialog([put_back])              # nothing can be put back: the newest row is selected, button off
        assert dialog.current_row() is put_back and not dialog.put_back_button.isEnabled()
        dialog.close()
        names = [f"Map{n:03}.json" for n in range(30)]
        long_row = viewmodel.BackupRow("op3", "2026-12-18 20:05", "your text edit in …", "Applied", tuple(names),
                                       "Changed 30 files: …", True, True)
        dialog = BackupsDialog([long_row] + rows)
        assert not dialog.files_button.isHidden(), "no way to see the files of a long change"
        seen = []
        dialog.run_names = seen.append                  # do not open a real modal window here
        dialog.show_files()
        assert dialog.names_dialog is None, "the finished small window is still held"
        names_box = seen[0]
        assert names_box.names == names and names_box.list.count() == 30, names_box.list.count()
        names_box.filter.setText("map02")
        assert names_box.list.count() == 10 and "10 of 30" in names_box.count.text(), names_box.count.text()
        names_box.copy()
        from PySide6.QtWidgets import QApplication
        assert QApplication.clipboard().text().split("\n") == names[20:], "the copy is not what is shown"
        names_box.filter.setText("nothing like this")
        assert names_box.list.count() == 0 and not names_box.copy_button.isEnabled()
        dialog.tree.setCurrentItem(dialog.items[1])     # a change of one file: no button
        assert dialog.files_button.isHidden()
        names_box.close()
        dialog.close()
        s.note = "2 rows, button follows the row, the files of a long change in a small window"


def find_and_replace_all(ctx):
    project_data = ctx.project_data
    snapshot_of = ctx.snapshot_of
    tmp = ctx.tmp
    viewmodel = ctx.viewmodel
    win = ctx.win
    write_project = ctx.write_project
    with step("find and replace in the whole project: the list, the ticks, one preview, one Apply, one Undo") as s:
        from rpg_story_window.search_dialog import SearchDialog
        from tests.fixtures import command
        talk = project_data()
        talk["Map001.json"]["events"][2]["pages"][0]["list"] = [
            command(101, ["", 0, 0, 2, "Elsie"]), command(401, ["Hello Elsie, Elsie!"]), command(0, [])]
        talk["CommonEvents.json"][1]["list"] = [command(108, ["ask elsie"]), command(0, [])]
        texted = str(write_project(Path(tmp.name) / "texted", talk))
        assert win.open_project(texted) is True
        pump()
        texts = viewmodel.printed_texts(win.loaded)
        assert list(texts) == ["CommonEvents.json", "Map001.json", "Troops.json"], list(texts)
        dialog = SearchDialog(texts)
        assert not dialog.preview_button.isEnabled(), "Preview before any search"
        dialog.find_edit.setText("elsie")
        dialog.find()
        assert len(dialog.items) == 3 and dialog.ticked == 3, (len(dialog.items), dialog.ticked)
        assert "3 places in 2 files" in dialog.status.text(), dialog.status.text()
        assert dialog.preview_button.isEnabled()
        dialog.case_box.setChecked(True)
        dialog.find()
        assert len(dialog.items) == 1, "Match case did not narrow the list"
        dialog.case_box.setChecked(False)
        dialog.find()
        dialog.find_edit.setText("nobody")
        dialog.find()
        assert not dialog.items and not dialog.preview_button.isEnabled() and "Not found" in dialog.status.text()
        dialog.find_edit.setText("")
        dialog.find()
        assert not dialog.preview_button.isEnabled(), "an empty search can be previewed"
        dialog.find_edit.setText("Elsie")
        dialog.replace_edit.setText("Bob")
        dialog.find()
        dialog.find_edit.setText("Elsi")                          # typed after Find: the list is stale
        dialog.find_edit.textEdited.emit("Elsi")
        assert not dialog.preview_button.isEnabled() and "Find" in dialog.status.text(), dialog.status.text()
        dialog.find_edit.setText("Elsie")
        dialog.word_box.setChecked(True)                          # an option after Find: stale as well
        assert not dialog.preview_button.isEnabled()
        dialog.word_box.setChecked(False)
        dialog.replace_edit.setText("Bobby")                      # the replacement alone is fine
        assert dialog.preview_button.isEnabled()
        dialog.replace_edit.setText("Bob")
        from PySide6.QtCore import Qt
        dialog.items[0][0].setCheckState(0, Qt.CheckState.Unchecked)
        assert dialog.ticked == 2
        dialog.none_button.click()
        assert dialog.ticked == 0 and not dialog.preview_button.isEnabled(), "Preview with nothing ticked"
        dialog.all_button.click()
        dialog.items[0][0].setCheckState(0, Qt.CheckState.Unchecked)
        dialog.accept()
        assert dialog.request is not None and dialog.request.skip == {dialog.items[0][1].key}, dialog.request
        again = SearchDialog(texts, request=dialog.request)         # back from a refused preview
        assert again.find_edit.text() == "Elsie" and again.ticked == 2 and again.replace_edit.text() == "Bob"
        dialog.close()
        again.close()
        before = snapshot_of(texted)
        shown = []

        def answer(box):
            shown.append(box)
            if isinstance(box, SearchDialog):
                box.find_edit.setText("Elsie")
                box.replace_edit.setText("Bob")
                box.find()
                box.accept()
            return True
        win._run_dialog = answer
        win._inform = lambda title, text: shown.append((title, text))
        win._confirm = lambda title, text: True
        win.find_and_replace()
        pump()
        assert shown[-1][0] == "Changed", shown[-1]
        preview_box = [b for b in shown if not isinstance(b, (SearchDialog, tuple))][0]
        lines = preview_box.preview.lines          # the widget is gone by now: the dialog was given back
        assert lines[0].startswith('Find and replace: "Elsie" -> "Bob"'), lines[:2]
        assert lines[1].startswith("Ticked: 3 places in 2 files"), lines[:3]
        assert lines[2].startswith("Would really change: 2 command lists in 2 files"), lines[:3]
        changed = {n for n, h in snapshot_of(texted).items() if before.get(n) != h and not n.startswith("backups")}
        assert {"Map001.json", "CommonEvents.json"} <= {Path(n).name for n in changed}, changed
        assert "Bob" in (Path(texted) / "Map001.json").read_text(encoding="utf-8")
        assert '"Elsie"' in (Path(texted) / "Map001.json").read_text(encoding="utf-8"), "the speaker was changed"
        undo_newest(win)
        pump()
        assert shown[-1][0] == "Undone", shown[-1]
        assert snapshot_of(texted) == before, "Undo did not put every file back"
        # "Show in the tree": the page is selected, and the search comes back when the dialog is opened again
        assert win.open_project(texted) is True
        pump()
        opened_with = []

        def show_then_reopen(box):
            opened_with.append((box.find_edit.text(), box.ticked, len(box.items)))
            if len(opened_with) == 1:
                box.find_edit.setText("Elsie")
                box.find()
                box.tree.setCurrentItem(box.items[-1][0])
                assert box.show_button.isEnabled(), "no way to show the chosen place"
                box.items[0][0].setCheckState(0, Qt.CheckState.Unchecked)
                box.show_place()
                assert box.place is not None and box.state is not None
            return False
        # the state is what is typed now; unticked places only count while the list belongs to the word
        probe = SearchDialog(texts)
        probe.find_edit.setText("Elsie")
        probe.find()
        probe.items[0][0].setCheckState(0, Qt.CheckState.Unchecked)
        probe.find_edit.setText("Bob")                            # typed, Find not pressed
        probe.word_box.setChecked(True)
        state = probe._state()
        assert (state.needle, state.whole_word, state.skip) == ("Bob", True, frozenset()), state
        probe.find_edit.setText("")
        probe.reject()
        assert probe.state is not None and probe.state.needle == "", "closing with an empty word kept the old one"
        probe.close()
        win._run_dialog = show_then_reopen
        win.search.setText("zzzz-no-row-has-this")              # the box above the tree hides every row
        win.run_search()
        win.find_and_replace()
        pump()
        assert win.search.text() == "", "the filter still hides the place that was shown"
        assert not win._hidden(win.tree.currentItem()), "the selected place is hidden"
        current = win.tree.currentItem()
        assert current is not None, "nothing selected in the tree"
        shown = current.text(0)
        assert shown == "page 1" and current.parent().text(0).startswith("event 3"), \
            (shown, current.parent().text(0))
        assert current.parent().parent().text(0) == "Map001.json", "the wrong file"
        win.find_and_replace()                      # opened again: the same word, the same unticked place
        assert opened_with == [("", 0, 0), ("Elsie", 2, 3)], opened_with
        s.note = "3 places in 2 files, ticks, preview, apply and undo, show in the tree, the search comes back"
