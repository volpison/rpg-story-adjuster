"""Steps about opening a project and the tree: a folder that is no project, the pages, selecting, uses, the search.

Each function is one step of `python -m rpg_story_window.smoke_test_qt`, in the order that file runs them; `ctx` holds
what the steps share (see `harness.Context`)."""
from __future__ import annotations

from pathlib import Path

from rpg_story_window.smoke_steps.harness import marked_lines, pump, step, walk_items


def no_project_gives_message(ctx):
    popups = ctx.popups
    tmp = ctx.tmp
    win = ctx.win
    with step("a folder that is no project gives a message, not a crash") as s:
        before = len(popups)
        assert win.open_project(str(Path(tmp.name) / "nowhere")) is False
        assert len(popups) == before + 1, popups
        s.note = popups[-1][-1][:70]


def open_project(ctx):
    folder = ctx.folder
    win = ctx.win
    with step("open the project") as s:
        assert win.open_project(folder) is True
        pump()
        top = win.tree.topLevelItemCount()
        assert top > 0, "no files in the tree"
        s.note = f"{top} files"


def open_every_page(ctx):
    win = ctx.win
    with step("open every page (lazy commands)") as s:
        pages = 0
        for item in list(walk_items(win.tree.invisibleRootItem())):
            if item.data(1, 0x0100) == "lazy":
                win.tree.expandItem(item)
                pages += 1
        pump()
        assert pages > 0, "no page had commands to open"
        s.note = f"{pages} pages"


def select_file(ctx):
    win = ctx.win
    with step("selecting a file shows only its properties") as s:
        win.tree.setCurrentItem(win.tree.topLevelItem(0))
        pump()
        assert win.properties.toPlainText().strip()
        assert win.records.toPlainText() == "" and not win.records.extraSelections()


def select_command(ctx):
    args = ctx.args
    viewmodel = ctx.viewmodel
    win = ctx.win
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


def records_and_text_panes(ctx):
    win = ctx.win
    with step("the records pane shows the file's own records, the text pane the printed text") as s:
        assert "code" in win.records.toPlainText()
        assert win.text.toPlainText().strip()


def find_uses_and_jump(ctx):
    args = ctx.args
    win = ctx.win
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


def picker_and_search(ctx):
    win = ctx.win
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
