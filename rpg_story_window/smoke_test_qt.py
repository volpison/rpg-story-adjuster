"""Drives the REAL window (real PySide6, hidden) through its main flows. Run it by hand; CI does not have PySide6.

    python -m rpg_story_window.smoke_test_qt                 # builds a small test project in a temp folder
    python -m rpg_story_window.smoke_test_qt --show          # the same, with a visible window
    python -m rpg_story_window.smoke_test_qt --project "D:\\Games\\MyGame\\data"
                                                             # READ-ONLY timings on your own project: open it,
                                                             # open every page, select every command of the
                                                             # first pages. Nothing is written to it.

Prints PASS/FAIL per step with timings. Exit code 0 = everything passed."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

RESULTS: list = []
APP = None


class step:
    """`with step("name") as s:` records PASS/FAIL and seconds, and keeps going after a failure."""
    def __init__(self, name):
        self.name, self.note = name, ""

    def __enter__(self):
        self.t = time.monotonic()
        print(f"... {self.name}", flush=True)
        return self

    def __exit__(self, et, ev, tb):
        dt = time.monotonic() - self.t
        note = self.note
        if et is not None:
            print("".join(traceback.format_exception(et, ev, tb)), flush=True)
            note = "".join(traceback.format_exception(et, ev, tb)).strip().splitlines()[-1]
        RESULTS.append((self.name, et is None, dt, note))
        print(f"    {'PASS' if et is None else 'FAIL'}  {dt:.2f}s  {note}", flush=True)
        return True


def pump(n=20):
    for _ in range(n):
        APP.processEvents()


def walk_items(item):
    for i in range(item.childCount()):
        child = item.child(i)
        yield child
        yield from walk_items(child)


def marked_lines(edit):
    return [s.cursor.blockNumber() for s in edit.extraSelections()]


def undo_newest(win) -> None:
    """What the person does to undo the last change: Edit, Undo and backups, then the button of the list."""
    from PySide6.QtWidgets import QDialog
    ask = win._run_dialog
    win._run_dialog = lambda dialog: (dialog.put_back_button.click(), dialog.result() == QDialog.DialogCode.Accepted)[1]
    try:
        win.undo_and_backups()
    finally:
        win._run_dialog = ask


def main() -> int:
    global APP
    import faulthandler
    faulthandler.enable()
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", help="read-only timing run on this existing project")
    ap.add_argument("--show", action="store_true", help="visible window (default: hidden)")
    args = ap.parse_args()
    if not args.show:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    with step("import PySide6 and the window") as s:
        import PySide6
        from PySide6.QtWidgets import QApplication, QMessageBox
        from rpg_story_window import viewmodel
        from rpg_story_window.window import MainWindow
        s.note = f"PySide6 {getattr(PySide6, '__version__', '?')}"
    if not RESULTS[-1][1]:
        return 1

    APP = QApplication.instance() or QApplication(sys.argv)
    popups: list = []
    QMessageBox.warning = staticmethod(lambda *a, **k: popups.append([str(x) for x in a[1:3]]))   # would block

    settings_home = tempfile.TemporaryDirectory(prefix="rpgsa_settings_")      # the test never touches your own settings
    os.environ["RPGSA_CONFIG"] = settings_home.name

    with step("create the window") as s:
        win = MainWindow()
        if args.show:
            win.show()
        pump()
        assert win.tree.topLevelItemCount() == 0
        assert win.help.isVisibleTo(win) or not win.isVisible()

    tmp = tempfile.TemporaryDirectory(prefix="rpgsa_smoke_")
    try:
        if args.project:
            folder = args.project
        else:
            from tests.fixtures import project_data, write_project
            folder = str(write_project(Path(tmp.name) / "data", project_data()))

        with step("a folder that is no project gives a message, not a crash") as s:
            before = len(popups)
            assert win.open_project(str(Path(tmp.name) / "nowhere")) is False
            assert len(popups) == before + 1, popups
            s.note = popups[-1][-1][:70]

        def snapshot_of(where):
            import hashlib
            base = Path(where)
            from rpg_story_adjuster.apply import backups_folder
            backups = backups_folder(base)                  # the tool's own backups are allowed to appear
            return {str(f.relative_to(base)): hashlib.sha256(f.read_bytes()).hexdigest()    # no asset kept in memory
                    for f in base.rglob("*") if f.is_file() and backups not in f.parents}

        def snapshot():
            return snapshot_of(folder)
        untouched = snapshot()

        with step("open the project") as s:
            assert win.open_project(folder) is True
            pump()
            top = win.tree.topLevelItemCount()
            assert top > 0, "no files in the tree"
            s.note = f"{top} files"

        with step("open every page (lazy commands)") as s:
            pages = 0
            for item in list(walk_items(win.tree.invisibleRootItem())):
                if item.data(1, 0x0100) == "lazy":
                    win.tree.expandItem(item)
                    pages += 1
            pump()
            assert pages > 0, "no page had commands to open"
            s.note = f"{pages} pages"

        with step("selecting a file shows only its properties") as s:
            win.tree.setCurrentItem(win.tree.topLevelItem(0))
            pump()
            assert win.properties.toPlainText().strip()
            assert win.records.toPlainText() == "" and not win.records.extraSelections()

        with step("selecting a command fills and marks both panes") as s:
            n = checked = 0
            limit = 10 ** 9 if not args.project else 400
            for item in walk_items(win.tree.invisibleRootItem()):
                node = win._node_of(item)
                if node is None or node.list_path is None or node.kind == "page":
                    continue
                win.tree.setCurrentItem(item)
                n += 1
                view = viewmodel.list_view(win.loaded, node)
                if view is None:
                    continue
                want = len(range(*view.record_range))
                assert len(marked_lines(win.records)) == want, (node.title, view.record_range)
                assert len(marked_lines(win.text)) == len(range(*view.text_range)), (node.title, view.text_range)
                checked += 1
                if n >= limit:
                    break
            assert checked > 0, "no command could be selected"
            s.note = f"{checked} commands"

        with step("the records pane shows the file's own records, the text pane the printed text") as s:
            assert "code" in win.records.toPlainText()
            assert win.text.toPlainText().strip()

        with step("find where a variable is used, and jump to a use") as s:
            win.kind.setCurrentIndex(1)
            win.pick.setEditText("4" if not args.project else "1")
            win.find_uses()
            pump()
            rows = win.uses.count()
            if not args.project:
                assert rows == 2, win.uses_heading.text
            jumped = 0
            for row in range(min(rows, 50)):
                win.uses.setCurrentRow(row)
                pump()
                if win.tree.currentItem() is not None and win._found[row].group in ("slot", "range"):
                    node = win._node_of(win.tree.currentItem())
                    assert node is not None and node.records is not None, win._found[row].text
                    jumped += 1
            assert win.uses_heading.text
            s.note = f"{rows} uses, {jumped} jumps"

        with step("the picker and the tree search") as s:
            win.kind.setCurrentIndex(0)
            pump()
            names = win.pick.count()
            first = win.tree.topLevelItem(0).text(0)
            tops = lambda: [win.tree.topLevelItem(i) for i in range(win.tree.topLevelItemCount())]    # noqa: E731
            before_place = win._place()                      # this step opens and closes rows: the next steps get theirs back
            win.search.setText("zzzz-nothing-matches")
            pump()
            assert not any(item.isHidden() for item in tops()), "typing alone searched"      # only Enter or the button search
            win.search.returnPressed.emit()                                                 # Enter in the box, by itself
            pump()
            assert all(item.isHidden() for item in tops()), "Enter did not search"
            win.search.setText("")                                                          # an emptied box shows everything
            pump()
            assert not any(item.isHidden() for item in tops())
            win.search.setText("zzzz-nothing-matches")
            win.search_button.click()                                                       # the Search button, by itself
            pump()
            assert all(item.isHidden() for item in tops()), "the Search button did not search"
            win.search.setText("")
            pump()
            assert not any(item.isHidden() for item in tops())
            query = first[:4].lower()
            win.search.setText(query)
            win.search.returnPressed.emit()
            pump()
            top = win.tree.topLevelItem(0)
            assert not top.isHidden(), "the search hid the row it was made from"
            win.tree.expandItem(top)                                                        # two levels open, a row selected
            assert top.childCount() > 0
            child = None
            for position in range(top.childCount()):                                        # an event with no commands (an empty
                win.tree.expandItem(top.child(position))                                    # common event) has nothing to close
                if top.child(position).childCount() > 0:
                    child = top.child(position)
                    break
            assert child is not None and child.isExpanded(), "no nested row to close"
            win.tree.setCurrentItem(child)
            pump()
            selected_trail = win._trail_of(win.tree.currentItem())
            win.collapse_all()                                                              # View, Collapse all rows
            still = [i.text(0) for i in walk_items(win.tree.invisibleRootItem()) if i.isExpanded()]
            assert not still, still
            assert win.tree.currentItem() is not None and win._trail_of(win.tree.currentItem()) == selected_trail, \
                "Collapse all changed the selected row"
            assert win.search.text() == query, "Collapse all touched the search box"
            win.search.setText("")
            pump()
            win.collapse_all()
            win._restore_place(before_place)                                                # the rows the next steps use
            pump()
            s.note = f"{names} named switches; Enter and the button search, an emptied box shows all, Collapse all"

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

        if not args.project:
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

        if not args.project:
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

        with step("the editor: colours, Enter keeps the indentation, Tab and Shift+Tab, light and dark") as s:
            from PySide6.QtCore import Qt
            from PySide6.QtTest import QTest
            from rpg_story_window.code_edit import CodeEdit
            edit = CodeEdit(choice="light")
            edit.show()

            def type_lines(*lines):
                for number, line in enumerate(lines):
                    if number:
                        QTest.keyClick(edit, Qt.Key.Key_Return)
                    for char in line:
                        QTest.keyClicks(edit, char)
            type_lines("  page 1", "if variable 4 >= 10", "wait 3", "else", "wait 1", "end if", "end page", "")
            pump()
            got = edit.toPlainText().split("\n")[:-1]               # the last line is the empty one after Enter
            assert got == ["  page 1", "    if variable 4 >= 10", "      wait 3", "    else", "      wait 1",
                           "    end if", "  end page"], got
            edit.setPlainText("x")
            edit.moveCursor(edit.textCursor().MoveOperation.End)
            QTest.keyClick(edit, Qt.Key.Key_Tab)
            assert edit.toPlainText() == "x ", repr(edit.toPlainText())
            edit.setPlainText("    a\n    b")
            edit.selectAll()
            QTest.keyClick(edit, Qt.Key.Key_Backtab)
            assert edit.toPlainText() == "  a\n  b", repr(edit.toPlainText())
            QTest.keyClick(edit, Qt.Key.Key_Tab)
            assert edit.toPlainText() == "    a\n    b", repr(edit.toPlainText())
            edit.setPlainText("set switch 5 = OFF")
            pump()
            formats = {f.format.foreground().color().name() for f in edit.document().firstBlock().layout().formats()}
            assert len(formats) >= 3, "the line has no colours"
            light_background = edit.styleSheet()
            edit.set_theme_choice("dark")
            assert edit.theme == "dark" and edit.styleSheet() != light_background
            edit.setPlainText("|😀Hi \\C[2]x|")                        # Qt counts an emoji as two units
            pump()
            colours = {(f.start, f.length): f.format.foreground().color().name()
                       for f in edit.document().firstBlock().layout().formats()}
            assert (6, 5) in colours and (1, 5) in colours and colours[(6, 5)] != colours[(1, 5)], colours   # the code, and "😀Hi "
            edit.setPlainText("abc")
            cursor = edit.textCursor()
            cursor.setPosition(1)
            cursor.setPosition(2, cursor.MoveMode.KeepAnchor)
            edit.setTextCursor(cursor)
            QTest.keyClick(edit, Qt.Key.Key_Return)
            assert edit.toPlainText() == "a\nc", repr(edit.toPlainText())
            edit.undo()
            assert edit.toPlainText() == "abc", "one Undo did not restore the text: " + repr(edit.toPlainText())
            desktop = CodeEdit(choice="auto").theme                  # what "like the desktop" means on this computer
            for before in ("dark", "light", "dark"):
                edit.set_theme_choice(before)
                edit.set_theme_choice("auto")
                assert edit.theme == desktop, f"auto after {before} gave {edit.theme}, the desktop is {desktop}"
            edit.setReadOnly(True)
            edit.setPlainText("a")
            edit.moveCursor(edit.textCursor().MoveOperation.End)
            QTest.keyClick(edit, Qt.Key.Key_Tab)
            assert edit.toPlainText() == "a", "a read-only editor changed"
            edit.close()
            s.note = "Enter, Tab, Shift+Tab, colours, dark"

        with step("the look of the text: diff colours, line numbers, wrapping, font, zoom") as s:
            from PySide6.QtCore import Qt
            from PySide6.QtGui import QFontDatabase
            from PySide6.QtTest import QTest
            from rpg_story_window import editorstyle, viewsettings
            from rpg_story_window.code_edit import CodeEdit
            from rpg_story_window.view_bar import FontDialog, ViewController
            lines = ["This is a preview. Nothing in your project was changed.", "",
                     "Map001.json · event 1 (A) · page 1: 1 added, 1 removed",
                     "    - if variable 4 >= 10", "    + if variable 4 >= 11", "        wait 3"]
            preview = CodeEdit(highlight="preview", view=viewsettings.View(theme="light"))
            preview.setPlainText("\n".join(lines))
            preview.show()
            pump()
            tinted = preview.extraSelections()
            assert len(tinted) == 4, f"{len(tinted)} tints, 2 lines and their 2 changed words were expected"
            first = tinted[0].format.background().color().name()
            assert first == editorstyle.DIFF_TINT["light"]["removed"], first
            words = [(t.cursor.selectedText(), t.format.background().color().name()) for t in tinted[2:]]
            assert words == [("10", editorstyle.WORD_TINT["light"]["removed"]),
                             ("11", editorstyle.WORD_TINT["light"]["added"])], words
            marks = {(f.start, f.length): f.format.foreground().color().name()
                     for f in preview.document().findBlockByNumber(4).layout().formats()}
            assert marks.get((4, 1)) == editorstyle.LIGHT["diff_added"].colour, marks
            for theme in ("light", "dark"):
                preview.set_theme_choice(theme)
                assert "QScrollBar::handle" in preview.styleSheet(), f"no scrollbar colours in the {theme} theme"
            preview.set_theme_choice("dark")
            dark = preview.extraSelections()               # keep the list: its formats belong to it (PySide6)
            assert len(dark) == 4 and dark[0].format.background().color().name() == editorstyle.DIFF_TINT["dark"]["removed"]
            preview.close()
            shown = CodeEdit(highlight="preview", view=viewsettings.View(numbers=True))
            controller = ViewController(viewsettings.View(numbers=True), None, shown, numbers=False)
            assert not controller.view.numbers and shown._gutter.isHidden(), "a preview showed line numbers"
            assert controller.bar.numbers.isHidden(), "the preview has a line-numbers box"
            controller.changed(numbers=True)
            assert not shown.view.numbers, "a preview accepted line numbers"
            shown.close()

            edit = CodeEdit(view=viewsettings.View())
            edit.setPlainText("\n".join(f"line {n}" for n in range(1, 120)))
            edit.resize(400, 200)
            edit.show()
            pump()
            assert edit.viewportMargins().left() == 0 and edit._gutter.isHidden()
            edit.apply_view(viewsettings.View(numbers=True))
            pump()
            narrow = edit.viewportMargins().left()
            assert narrow > 0 and edit._gutter.isVisible(), "line numbers did not appear"
            edit.setPlainText("\n".join(["x"] * 1200))
            pump()
            assert edit.viewportMargins().left() > narrow, "the numbers' room did not grow with 4 digits"
            edit.apply_view(viewsettings.View(numbers=False))
            assert edit.viewportMargins().left() == 0
            edit.apply_view(viewsettings.View(wrap=True))
            assert edit.lineWrapMode() == edit.LineWrapMode.WidgetWidth
            edit.apply_view(viewsettings.View(wrap=False, font_size=17))
            assert edit.lineWrapMode() == edit.LineWrapMode.NoWrap and edit.font().pointSize() == 17, edit.font().pointSize()
            monospaced = [f for f in QFontDatabase.families() if QFontDatabase.isFixedPitch(f)]
            if monospaced:
                edit.apply_view(viewsettings.View(font_family=monospaced[0], font_size=12))
                assert edit.font().family() == monospaced[0], (edit.font().family(), monospaced[0])
            zooms = []
            edit.zoom_requested.connect(zooms.append)
            QTest.keyClick(edit, Qt.Key.Key_Plus, Qt.KeyboardModifier.ControlModifier)
            QTest.keyClick(edit, Qt.Key.Key_Minus, Qt.KeyboardModifier.ControlModifier)
            QTest.keyClick(edit, Qt.Key.Key_0, Qt.KeyboardModifier.ControlModifier)
            assert zooms == [1, -1, 0], zooms
            edit.setReadOnly(True)
            QTest.keyClick(edit, Qt.Key.Key_Plus, Qt.KeyboardModifier.ControlModifier)
            assert zooms[-1] == 1, "a read-only text did not zoom"
            edit.close()

            kept = []
            holder = CodeEdit(view=viewsettings.View())
            control = ViewController(viewsettings.View(), lambda **c: (kept.append(c), viewsettings.View().changed(**c))[1], holder)
            control.bar.wrap.setChecked(True)
            control.bar.numbers.setChecked(True)
            control.bar.theme_box.setCurrentIndex(2)
            control.bar.ask_font = lambda: {"font_family": "", "font_size": 15}
            control.bar.choose_font()
            control.zoom(-1)
            assert kept[:3] == [{"wrap": True}, {"numbers": True}, {"theme": "dark"}], kept
            assert kept[3] == {"font_family": "", "font_size": 15}, kept
            assert list(kept[4]) == ["font_size"], kept                # zoom(-1) asks only for a size
            before = len(kept)
            assert len(control.shortcuts) == 4, "the zoom shortcuts are missing"
            for shortcut in control.shortcuts:
                shortcut.activated.emit()
            assert [list(c) for c in kept[before:]] == [["font_size"]] * 4, kept[before:]   # each zoom key asked for a size
            sideways = CodeEdit(view=viewsettings.View(numbers=True))
            assert sideways.viewportMargins().left() > 0 and not sideways._gutter.isHidden(), "numbers not shown at start"
            sideways.close()
            dialog = FontDialog(viewsettings.View(font_size=13))
            assert dialog.choice()["font_size"] == 13
            dialog.use_system = True
            assert dialog.choice() == {"font_family": "", "font_size": 0}
            win2 = win.view
            win.set_view(wrap=True, numbers=True)
            assert win.text.lineWrapMode() == win.text.LineWrapMode.WidgetWidth and not win.text._gutter.isHidden()
            assert win.records._gutter.isHidden(), "the records pane got line numbers"
            win.set_view(wrap=win2.wrap, numbers=win2.numbers)
            s.note = "tints, gutter, wrap, font, zoom keys, the controls"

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

        with step("several files: the picker, one tab each, marks on changed tabs, one bar for every tab") as s:
            from PySide6.QtCore import Qt
            from rpg_story_window import viewmodel
            from rpg_story_window.files_dialog import FilesDialog
            from rpg_story_window.multi_text_dialog import MultiTextDialog
            files = viewmodel.files_with_text(win.loaded)
            if len(files) < 2:                                  # an own project with a single event file
                s.note = "skipped: fewer than 2 event files"
            else:
                picker = FilesDialog(files, preselected=(files[1][0],))
                assert picker.chosen == [files[1][0]] and picker.ok_button.isEnabled()
                picker.items[1].setCheckState(Qt.CheckState.Unchecked)
                assert picker.chosen == [] and not picker.ok_button.isEnabled(), "OK with nothing ticked"
                for item in picker.items:
                    item.setCheckState(Qt.CheckState.Checked)
                assert picker.chosen == [name for name, _ in files], picker.chosen
                picker.close()
                texts = viewmodel.texts_of_files(win.loaded, [name for name, _ in files[:2]])
                tabs = MultiTextDialog(texts, view=win.view)
                assert tabs.tabs.count() == 2 and not tabs.changed
                assert list(tabs.edited) == [t.file for t in texts]
                typed = {texts[0].file: texts[0].text + "\n"}           # as after a refused preview: typed text comes back
                again = MultiTextDialog(texts, view=win.view, current=typed)
                assert again.changed and "\u2022" in again.tabs.tabText(0) and "\u2022" not in again.tabs.tabText(1), \
                    "a tab with restored text has no dot"
                again.close()
                first = tabs.editors[texts[0].file]
                first.setPlainText(first.toPlainText() + "\n")
                pump()
                assert tabs.changed and "\u2022" in tabs.tabs.tabText(0) and "\u2022" not in tabs.tabs.tabText(1), \
                    [tabs.tabs.tabText(i) for i in range(2)]
                first.setPlainText(texts[0].text)
                pump()
                assert not tabs.changed and "\u2022" not in tabs.tabs.tabText(0), "the mark stayed after undoing the edit"
                tabs.look.changed(wrap=True)
                assert all(e.lineWrapMode() == e.LineWrapMode.WidgetWidth for e in tabs.editors.values()), "the bar did not reach every tab"
                tabs.close()
                from rpg_story_window import external_editor
                from rpg_story_window.text_dialog import ExternalHooks
                started, told = [], []
                hooks = ExternalHooks(choose_editor=lambda: "fake-editor.exe",
                                      start=lambda texts: external_editor.MultiSession.start(texts),
                                      launch=lambda editor, paths: (started.append(list(paths)), "")[1],
                                      inform=lambda title, text: told.append((title, text)))
                outer = MultiTextDialog(texts, view=win.view, external=hooks)
                assert not outer.external_button.isHidden(), "no button for the own editor"
                outer.start_external()
                assert outer.session is not None and len(started[0]) == 2, started
                assert all(e.isReadOnly() for e in outer.editors.values()), "a tab stayed editable meanwhile"
                scratch_folder = outer.session.folder
                second = outer.session.sessions[texts[1].file]
                second.path.write_text(texts[1].text.replace("\n", "\r\n") + "\r\n", encoding="utf-8", newline="")
                assert outer._load_saved(), told
                assert outer.edited[texts[1].file] == texts[1].text + "\n" and "\u2022" in outer.tabs.tabText(1), "the save did not come back"
                outer.session.sessions[texts[0].file].path.write_bytes(b"\xff\xfe")
                assert not outer._load_saved(final=True) and texts[0].file.split(".")[0] in outer.waiting.text(), outer.waiting.text()
                outer.confirm_drop_saved = lambda: True
                assert outer.stop_external() and outer.session is None and not scratch_folder.exists(), "the session did not end"
                assert not any(e.isReadOnly() for e in outer.editors.values()), "the tabs stayed read-only"
                outer.confirm_discard = lambda: True                   # (a tab was changed: closing asks)
                outer.close()
                s.note = f"{len(files)} files to pick from, 2 tabs, own editor with 2 scratch files"

        with step("the find box in the editors: next, previous, options, wrapping, the tab that is showing") as s:
            from rpg_story_window.multi_text_dialog import MultiTextDialog
            from rpg_story_window.text_dialog import TextEditDialog
            sample = "event 1 \"Elsie\"\n  |Elsie met elsie.|\n  |\U0001F600 Elsieville, Elsie|\nend event\n"
            one = TextEditDialog("a page", sample)
            bar = one.find
            assert bar.isHidden(), "the find bar is open from the start"
            bar.open_bar()
            assert not bar.isHidden()
            bar.box.setText("elsie")
            pump()
            assert bar.count.text() == "1 of 5", bar.count.text()
            assert one.editor.textCursor().selectedText() == "Elsie"
            bar.go_next()
            assert bar.count.text() == "2 of 5" and one.editor.textCursor().selectedText() == "Elsie"
            bar.go_next()
            bar.go_next()                                       # the one after the emoji: the places are not shifted
            assert bar.count.text() == "4 of 5" and one.editor.textCursor().selectedText() == "Elsie", bar.count.text()
            cur = one.editor.textCursor()
            assert cur.selectionStart() - cur.block().position() == 6, "the emoji moved the place"
            bar.go_next()
            bar.go_next()
            assert bar.count.text() == "1 of 5", "no wrapping at the end"
            bar.go_previous()
            assert bar.count.text() == "5 of 5", "no wrapping at the start"
            bar.match_case.setChecked(True)
            bar.box.setText("Elsie")
            bar.whole_word.setChecked(True)
            pump()
            assert bar.count.text().endswith(" of 3"), bar.count.text()
            bar.box.setText("Elsie")
            bar.match_case.setChecked(False)
            bar.whole_word.setChecked(False)
            pump()
            assert bar._escape.isEnabled(), "Esc is not taken by the open bar"
            cursor = one.editor.textCursor()
            cursor.removeSelectedText()
            one.editor.setTextCursor(cursor)
            assert bar._later.isActive(), "a change of the text does not refresh the count"
            bar.refresh_count()
            assert bar.count.text() == "4 found", bar.count.text()    # one place was deleted; none is selected now
            bar.go_next()
            assert " of 4" in bar.count.text(), bar.count.text()
            cursor = one.editor.textCursor()
            bar._later.stop()
            cursor.clearSelection()                                   # the person clicks elsewhere: nothing is selected
            one.editor.setTextCursor(cursor)
            assert bar._later.isActive(), "moving the cursor does not refresh the count"
            bar.refresh_count()
            assert bar.count.text() == "4 found", bar.count.text()
            one.editor.undo()                                         # the deleted place is back
            bar.refresh_count()
            assert bar.count.text() == "5 found" or bar.count.text().endswith(" of 5"), bar.count.text()
            bar._escape.activated.emit()                              # Esc with the focus anywhere in the dialog
            assert bar.isHidden() and not bar._escape.isEnabled(), "Esc did not close the bar"
            bar.open_bar()
            bar.box.setText("zzz")
            assert bar.count.text() == "Not found"
            bar.box.setText("")
            assert bar.count.text() == "" and not one.changed, "the find box changed the text"
            bar.close_bar()
            assert bar.isHidden()
            one.close()
            two = MultiTextDialog([type("T", (), {"file": "A.json", "text": "alpha one\n"})(),
                                   type("T", (), {"file": "B.json", "text": "beta one\none again\n"})()], view=win.view)
            two.find.open_bar()
            two.find.box.setText("one")
            pump()
            assert two.find.count.text() == "1 of 1", two.find.count.text()
            two.tabs.setCurrentIndex(1)
            pump()
            assert two.find.count.text() == "1 of 2" and two.editors["B.json"].textCursor().selectedText() == "one", \
                "the bar did not follow the tab"
            first_tab = two.editors["A.json"]
            first_tab.setPlainText("")                              # a tab that is not showing: no count for it
            assert two.find.count.text() == "1 of 2", two.find.count.text()
            assert two.changed, "the emptied tab is not marked"
            two.close()
            s.note = "one text and two tabs; Next, Previous, wrapping, options, an emoji before a place"

        if not args.project:
            with step("edit a page in your own editor: scratch file, read-only, text comes back, folder removed") as s:
                from rpg_story_window.text_dialog import ExternalHooks, TextEditDialog
                from rpg_story_window import external_editor
                page_item = next(item for item in walk_items(win.tree.invisibleRootItem())
                                 if (win._node_of(item) is not None and win._node_of(item).kind == "page"
                                     and viewmodel.page_text(win.loaded, win._node_of(item)) is not None))
                win.tree.setCurrentItem(page_item)               # Undo reopened the project: choose a page again
                pump()
                page = win._page
                assert page is not None, "no page is selected"
                inform = []
                launched = []
                sessions = []

                def start(text):
                    session = external_editor.Session.start(page.title, text)
                    sessions.append(session)
                    return session

                def launch(editor, path):
                    launched.append((editor, Path(path)))
                    return ""
                hooks = ExternalHooks(lambda: "fake-editor.exe", start, launch, lambda t, m: inform.append((t, m)))
                dialog = TextEditDialog(page.title, page.text, win, original=page.text, external=hooks)
                dialog.start_external()
                pump()
                assert launched and launched[0][0] == "fake-editor.exe", "the editor was not started"
                scratch = launched[0][1]
                assert scratch.suffix == ".rpgsa" and scratch.read_text(encoding="utf-8") == page.text
                assert str(scratch.parent) != str(folder) and Path(folder) not in scratch.parents
                assert dialog.editor.isReadOnly() and not dialog.external_button.isEnabled()
                saved = page.text.replace("if variable 4 >= 10", "if variable 4 >= 11")
                scratch.write_text(saved.replace("\n", "\r\n"), encoding="utf-8", newline="")
                dialog._load_saved()
                pump()
                assert dialog.edited == saved and dialog.changed, "the saved text did not come back"
                dialog.stop_external()
                assert not dialog.editor.isReadOnly() and dialog.external_button.isEnabled()
                assert not scratch.parent.exists(), "the scratch folder was left behind"
                dialog.start_external()                               # again: a second session
                scratch2 = launched[1][1]
                scratch2.write_text(page.text, encoding="utf-8", newline="")
                dialog.accept()                                       # a save just before the click is not lost
                assert dialog.edited == page.text and not scratch2.parent.exists()
                dialog.start_external()                               # an unreadable save keeps the session
                unreadable = launched[-1][1]
                unreadable.write_bytes(b"\xff\xfe bad")
                assert dialog._load_saved() is False and "UTF-8" in dialog.waiting.text()
                dialog.confirm_drop_saved = lambda: False
                assert dialog.stop_external() is False and dialog.session is not None and unreadable.exists()
                unreadable.write_text(page.text, encoding="utf-8", newline="")   # readable again, same text
                assert dialog._load_saved() is True and "UTF-8" not in dialog.waiting.text(), "the error stayed"
                unreadable.write_bytes(b"\xff\xfe bad")
                assert dialog._load_saved() is False
                dialog.confirm_drop_saved = lambda: True
                assert dialog.stop_external() is True and dialog.session is None and not unreadable.parent.exists()
                failing = TextEditDialog(page.title, page.text, win, original=page.text,
                                         external=ExternalHooks(lambda: "x.exe", start, lambda e, p: "could not start", hooks.inform))
                failing.start_external()
                assert inform[-1][0] == "Cannot start your editor" and not failing.editor.isReadOnly()
                assert not sessions[-1].folder.exists(), "a failed start left its folder"
                s.note = "scratch file outside the game, CRLF read back, folder removed"

        if not args.project:
            with step("map names from MapInfos.json: on the rows of the tree, found by the search, in the file picker") as s:
                import json as _json
                named = Path(tmp.name) / "named"
                named_data = project_data()
                named_data["Map002.json"] = named_data["Map001.json"]            # a second map file
                named_data["Map003.json"] = {"events": [None], "data": [0]}          # a map with no events: only a folder
                named_folder = write_project(named, named_data)
                (named_folder / "MapInfos.json").write_text(_json.dumps([
                    None, {"id": 1, "name": "Campus", "parentId": 0, "order": 1, "expanded": True},
                    {"id": 2, "name": "Campus_Night", "parentId": 1, "order": 2, "scrollX": 5, "scrollY": 6},
                    {"id": 3, "name": "Lobby", "parentId": 0, "order": 3},
                    {"id": 4, "name": "Annex", "parentId": 3, "order": 4}]),                # listed, its file is not there
                    encoding="utf-8")
                before_bytes = (named_folder / "Map001.json").read_bytes()
                assert win.open_project(str(named_folder)) is True
                pump()
                rows = {win.tree.topLevelItem(i).text(0): win.tree.topLevelItem(i) for i in range(win.tree.topLevelItemCount())}
                assert "Map001.json  —  Campus" in rows and "Map002.json  —  Campus › Campus_Night" in rows, list(rows)
                win.search.setText("campus_night")                              # the name of a map finds its row
                win.run_search()
                pump()
                shown = [t for t, item in rows.items() if not item.isHidden()]
                assert shown == ["Map002.json  —  Campus › Campus_Night"], shown
                win.search.setText("campus")                                    # the name of a folder finds all below it
                win.run_search()
                pump()
                assert not any(rows[t].isHidden() for t in rows if "Campus" in t), "a map under Campus is hidden"
                assert rows["Map003.json  —  Lobby"].isHidden(), "the search kept a map that does not match"
                win.search.setText("")
                pump()
                folder_row = rows["Map003.json  —  Lobby"]                      # a map that is only a folder has a row too
                assert folder_row.text(1) == "no events, a folder for 1 map", folder_row.text(1)
                assert rows["Map004.json  —  Lobby › Annex"].text(1) == "not in the data folder"
                win.tree.setCurrentItem(folder_row)
                pump()
                shown = win.properties.toPlainText()
                assert "map name: Lobby" in shown and "only serves as a folder for other maps" in shown, shown
                assert not win.edit_text_button.isEnabled(), "a map without events offers text to edit"
                assert folder_row.childCount() == 0
                win.tree.setCurrentItem(rows["Map002.json  —  Campus › Campus_Night"])
                pump()
                shown = win.properties.toPlainText()
                assert "map name: Campus_Night" in shown and "parent map: Map001.json (Campus)" in shown, shown
                win.tree.setCurrentItem(rows["Map001.json  —  Campus"])
                pump()
                shown = win.properties.toPlainText()
                assert "parent map: none" in shown and "maps inside it: 1: Map002.json (Campus_Night)" in shown, shown
                picks = dict(viewmodel.files_with_text(win.loaded))
                assert picks["Map002.json"].startswith("Campus › Campus_Night — "), picks["Map002.json"]
                assert "Map003.json" not in picks and "Map004.json" not in picks, "the picker offers a map without events"
                assert (named_folder / "Map001.json").read_bytes() == before_bytes, "reading MapInfos.json changed a file"
                s.note = "2 map rows with names and places, the search finds by name, the picker says it too, the Properties box names the parent map, a folder map and a missing map have rows"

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

        if not args.project:
            with step("a project without events shows the help text") as s:
                empty = Path(tmp.name) / "empty"
                empty.mkdir()
                (empty / "System.json").write_text("{}", encoding="utf-8")
                assert win.open_project(str(empty)) is True
                pump()
                assert win.tree.topLevelItemCount() == 0
                assert "no events" in win.help.text()

        with step("no file of the project was changed") as s:
            assert snapshot() == untouched, "a file of the project changed"
            s.note = "every file has the same bytes as before"
    finally:
        win.close()
        tmp.cleanup()
        settings_home.cleanup()

    failed = [r for r in RESULTS if not r[1]]
    print()
    print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
