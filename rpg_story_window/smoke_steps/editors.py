"""Steps about the text editors: colours and keys, the look of the text, several files, the find box, the person's own editor.

Each function is one step of `python -m rpg_story_window.smoke_test_qt`, in the order that file runs them; `ctx` holds
what the steps share (see `harness.Context`)."""
from __future__ import annotations

from pathlib import Path

from rpg_story_window.smoke_steps.harness import pump, step, walk_items


def editor_colours_and_keys(ctx):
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


def text_look(ctx):
    win = ctx.win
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


def several_files(ctx):
    win = ctx.win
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


def find_box(ctx):
    win = ctx.win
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


def own_editor(ctx):
    folder = ctx.folder
    viewmodel = ctx.viewmodel
    win = ctx.win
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
