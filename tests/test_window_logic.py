"""The window's own logic, run against a stand-in for PySide6 (CI and most machines here do not have it).

This catches mistakes in what the window code does with `viewmodel` (names, arguments, the lazy tree, the marked
lines). It cannot tell whether real Qt draws it: that is `rpg_story_window/smoke_test_qt.py`, run by hand."""
import json
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster import textsearch  # noqa: E402
from tests.fixtures import project_data, write_project  # noqa: E402


class _Any:
    """Anything: every attribute is another `_Any` (the same one each time), calling it gives another."""
    def __init__(self, *args, **kwargs):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        value = _Any()
        setattr(self, name, value)
        return value

    def __call__(self, *args, **kwargs):
        return _Any()


class Switch(_Any):
    """A button or an action: it keeps whether it is enabled."""
    def __init__(self, *args, **kwargs):
        self.enabled = True

    def setEnabled(self, enabled):
        self.enabled = bool(enabled)

    def setText(self, text):
        self.label = text


class StatusBar:
    def __init__(self):
        self.last = ""

    def showMessage(self, text, *args):
        self.last = text


class Main(_Any):
    """The main window: it keeps one status bar and what was last said in it."""
    def statusBar(self):
        if "_status_bar" not in self.__dict__:          # (`hasattr` is always true on an `_Any`)
            self.__dict__["_status_bar"] = StatusBar()
        return self.__dict__["_status_bar"]


class Item:
    """A tree row: its texts, its children, and the data stored in it."""
    def __init__(self, texts=()):
        self.texts, self.kids, self.data_store = list(texts), [], {}
        self.hidden = False
        self.is_expanded = False

    def isExpanded(self):
        return self.is_expanded

    def addChild(self, item):
        self.kids.append(item)

    def text(self, column):
        return self.texts[column]

    def setHidden(self, hidden):
        self.hidden = hidden

    def isHidden(self):
        return self.hidden

    def parent(self):
        return None

    def child(self, position):
        return self.kids[position]

    def childCount(self):
        return len(self.kids)

    def takeChildren(self):
        kids, self.kids = self.kids, []
        return kids

    def setData(self, column, role, value):
        self.data_store[(column, role)] = value

    def data(self, column, role):
        return self.data_store.get((column, role))


class Document:
    def __init__(self, text):
        self.lines = text.split("\n") if text else [""]

    def blockCount(self):
        return len(self.lines)

    def findBlockByNumber(self, number):
        return number


class Edit(_Any):
    LineWrapMode = _Any()

    def __init__(self, *args, **kwargs):
        self.text, self.selections, self.cursor = "", [], None

    def setPlainText(self, text):
        self.text = text

    def clear(self):
        self.text, self.selections = "", []

    def document(self):
        return Document(self.text)

    def setExtraSelections(self, selections):
        self.selections = list(selections)

    def setTextCursor(self, cursor):
        self.cursor = cursor

    def palette(self):
        return _Any()


class Tree(_Any):
    def __init__(self, *args, **kwargs):
        self.root = Item()
        self.expanded = []
        self.current = self.scrolled = None

    def invisibleRootItem(self):
        return self.root

    def clear(self):
        self.root = Item()
        self.expanded = []
        self.current = None

    def expandItem(self, item):
        self.expanded.append(item)
        item.is_expanded = True

    def collapseItem(self, item):
        item.is_expanded = False

    def currentItem(self):
        return self.current

    def setCurrentItem(self, item):
        self.current = item

    def scrollToItem(self, item):
        """Like Qt: every row above the one shown is opened."""
        self.scrolled = item

        def above(parent):
            for kid in parent.kids:
                if kid is item or above(kid):
                    parent.is_expanded = parent is not self.root
                    return True
            return False
        above(self.root)


class Combo(_Any):
    """A combo box: an index, a list of choices, and (when editable) the text in it."""
    def __init__(self, *args, **kwargs):
        self.current, self.items, self.typed = 0, [], ""

    def currentIndex(self):
        return self.current

    def setCurrentIndex(self, index):
        self.current = index

    def clear(self):
        self.items, self.typed = [], ""

    def addItems(self, texts):
        self.items = list(texts)

    def clearEditText(self):
        self.typed = ""

    def currentText(self):
        return self.typed


class Rows(_Any):
    """A list widget: rows of text."""
    def __init__(self, *args, **kwargs):
        self.rows = []

    def clear(self):
        self.rows = []

    def addItem(self, item):
        self.rows.append(item)

    def row(self, item):
        return self.rows.index(item)


class Label(_Any):
    def __init__(self, text="", *args, **kwargs):
        self.text = text

    def setText(self, text):
        self.text = text


class RowItem:
    def __init__(self, text):
        self.text = text


class Selection:
    def __init__(self):
        self.format, self.cursor = _Any(), None


def _fake_pyside():
    core, gui, widgets = (types.ModuleType("PySide6.QtCore"), types.ModuleType("PySide6.QtGui"),
                          types.ModuleType("PySide6.QtWidgets"))
    core.Qt = _Any()
    core.QTimer = _Any
    gui.QAction = Switch
    for name in ("QActionGroup", "QColor", "QFontDatabase", "QKeySequence", "QTextCursor", "QTextFormat"):
        setattr(gui, name, _Any())                     # used as namespaces or called: an instance does both
    widgets.QMainWindow = Main
    widgets.QPushButton = Switch
    for name in ("QSplitter", "QVBoxLayout", "QHBoxLayout", "QWidget", "QDialog",
                 "QCheckBox", "QDialogButtonBox", "QTabWidget"):
        setattr(widgets, name, _Any)                   # subclassed or built
    for name in ("QApplication", "QFileDialog", "QMessageBox"):
        setattr(widgets, name, _Any())
    widgets.QPlainTextEdit = Edit
    widgets.QLabel = Label
    widgets.QComboBox = Combo
    widgets.QLineEdit = _Any
    widgets.QCompleter = _Any()
    widgets.QListWidget = Rows
    widgets.QListWidgetItem = RowItem
    widgets.QTextEdit = types.SimpleNamespace(ExtraSelection=Selection)
    widgets.QTreeWidget = Tree
    widgets.QTreeWidgetItem = Item
    colours = types.ModuleType("rpg_story_window.code_edit")          # the colours need real Qt: the smoke test has them
    colours.RpgsaHighlighter = _Any
    colours.apply_theme = lambda edit, highlighter, choice: "light"
    colours.CodeEdit = Edit
    colours.system_point_size = lambda: 10
    bar = types.ModuleType("rpg_story_window.view_bar")
    bar.ViewController = _Any
    bar.FontDialog = _Any
    find = types.ModuleType("rpg_story_window.find_bar")
    find.FindBar = _Any
    return {"PySide6": types.ModuleType("PySide6"), "PySide6.QtCore": core, "PySide6.QtGui": gui,
            "PySide6.QtWidgets": widgets, "rpg_story_window.code_edit": colours, "rpg_story_window.view_bar": bar,
            "rpg_story_window.find_bar": find}


class WindowLogic(unittest.TestCase):
    def setUp(self):
        import tempfile
        self.saved = {k: sys.modules.get(k) for k in ("PySide6", "PySide6.QtCore", "PySide6.QtGui",
                                                      "PySide6.QtWidgets", "rpg_story_window.window",
                                                      "rpg_story_window.change_dialog", "rpg_story_window.backups_dialog", "rpg_story_window.name_list_dialog",
                                                      "rpg_story_window.files_dialog", "rpg_story_window.multi_text_dialog", "rpg_story_window.search_dialog",
                                                      "rpg_story_window.text_dialog",
                                                      "rpg_story_window.code_edit", "rpg_story_window.view_bar",
                                                      "rpg_story_window.find_bar", "rpg_story_window.window_tree",
                                                      "rpg_story_window.window_editing", "rpg_story_window.window_look",
                                                      "rpg_story_window.window_search")}
        import os
        self.config = tempfile.TemporaryDirectory()                    # the window remembers settings: not the real ones
        self._config_before = os.environ.get("RPGSA_CONFIG")
        os.environ["RPGSA_CONFIG"] = self.config.name
        sys.modules.update(_fake_pyside())
        for part in ("window", "window_tree", "window_editing", "window_look", "window_search"):
            sys.modules.pop("rpg_story_window." + part, None)
        sys.modules.pop("rpg_story_window.change_dialog", None)
        sys.modules.pop("rpg_story_window.backups_dialog", None)
        sys.modules.pop("rpg_story_window.name_list_dialog", None)
        sys.modules.pop("rpg_story_window.files_dialog", None)
        sys.modules.pop("rpg_story_window.search_dialog", None)
        sys.modules.pop("rpg_story_window.multi_text_dialog", None)
        sys.modules.pop("rpg_story_window.text_dialog", None)
        from rpg_story_window import window, window_editing, window_tree
        self.window = window
        self.editing = window_editing                       # where the dialogs are opened: patch them there
        self.tree_part = window_tree
        self.long_jobs, self.steps, self.writing_jobs = [], [], []

        def direct(win, title, work, writes=False):                   # no thread here: the work runs at once, its steps noted
            self.long_jobs.append(title)
            if writes:
                self.writing_jobs.append(title)
            return work(lambda text, done=None, total=None: self.steps.append((text, done, total)))
        window.MainWindow._run_long = direct
        self.tmp = tempfile.TemporaryDirectory()
        self.folder = write_project(Path(self.tmp.name) / "data", project_data())

    def tearDown(self):
        import os
        self.tmp.cleanup()
        self.config.cleanup()
        if self._config_before is None:
            os.environ.pop("RPGSA_CONFIG", None)
        else:
            os.environ["RPGSA_CONFIG"] = self._config_before
        for key, value in self.saved.items():
            if value is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = value

    def make(self):
        win = self.window.MainWindow()
        self.assertTrue(win.open_project(self.folder))
        return win

    def find(self, parent, prefix):
        return next(k for k in parent.kids if k.texts[0].startswith(prefix))

    def path(self, win, *prefixes):
        item = win.tree.root
        for prefix in prefixes:
            item = self.find(item, prefix)
        return item

    def test_the_tree_is_filled_and_pages_open_lazily(self):
        win = self.make()
        files = win.tree.root.kids
        self.assertEqual([i.texts[0] for i in files], ["CommonEvents.json", "Map001.json", "Troops.json"])
        page = self.path(win, "Map001", "event 1", "page 1")
        self.assertEqual([k.texts[0] for k in page.kids], ["…"])
        win._expanded(page)
        self.assertEqual(page.kids[0].texts[0], "if variable 4 >= 10")
        self.assertGreater(len(page.kids[0].kids), 0)                 # the block's commands are there at once

    def test_selecting_a_command_marks_its_records_and_its_lines(self):
        win = self.make()
        page = self.path(win, "Map001", "event 1", "page 1")
        win._expanded(page)
        route = next(k for k in page.kids[0].kids if k.texts[0].startswith("set movement route"))
        win._selected(route, None)
        self.assertIn("title: set movement route", win.properties.text)
        self.assertEqual(len(win.records.selections), 3)               # records 3 to 5
        self.assertEqual(len(win.text.selections), 4)                  # text lines 3 to 6
        self.assertIn("   3  ", win.records.text)
        self.assertIn("end route", win.text.text)

    def test_the_edit_text_button_follows_the_selection(self):
        win = self.make()
        self.assertFalse(win.edit_text_button.enabled)
        win._selected(self.find(win.tree.root, "Map001"), None)
        self.assertTrue(win.edit_text_button.enabled)                   # a file: all of its text
        self.assertEqual(win._page.scope, "file")
        page = self.path(win, "Map001", "event 1", "page 1")
        win._selected(page, None)
        self.assertTrue(win.edit_text_button.enabled)
        self.assertTrue(win.edit_text_action.enabled)
        self.assertEqual(win._page.file, "Map001.json")
        win._selected(None, None)
        self.assertFalse(win.edit_text_button.enabled)

    def edit_window(self, texts):
        """A window with a page selected, an editor that answers from `texts` (None closes it) and a preview
        dialog that always says Apply."""
        win = self.change_window()
        win._selected(self.path(win, "Map001", "event 1", "page 1"), None)
        self.editor_saw = []
        answers = iter(texts)

        def editor(page, text):
            self.editor_saw.append(text)
            answer = next(answers)
            return answer(text) if callable(answer) else answer
        win._run_text_editor = editor
        return win

    def test_an_edited_page_is_previewed_applied_and_shown_again(self):
        win = self.edit_window([lambda text: text.replace("if variable 4 >= 10", "if variable 4 >= 11")])
        self.long_jobs.clear()
        before = (Path(self.tmp.name) / "data" / "Map001.json").read_bytes()
        win.edit_text()
        self.assertEqual(self.long_jobs, ["Checking your text", "Changing the project", "Opening the project"])
        self.assertEqual(self.writing_jobs, ["Changing the project"])
        self.assertNotEqual((Path(self.tmp.name) / "data" / "Map001.json").read_bytes(), before)
        self.assertEqual(self.messages[0][0], "Changed")
        self.assertIn("Done: 1 command list changed", self.messages[0][1])
        self.assertIn(("Writing Map001.json", 1, 1), self.steps)
        self.assertIn("Done: 1 command list", win.statusBar().last)

    def test_closing_the_editor_changes_nothing(self):
        win = self.edit_window([None])
        before = (Path(self.tmp.name) / "data" / "Map001.json").read_bytes()
        win.edit_text()
        self.assertEqual((Path(self.tmp.name) / "data" / "Map001.json").read_bytes(), before)
        self.assertEqual(win.statusBar().last, "Nothing was changed.")

    def test_a_refused_text_comes_back_to_the_editor_with_the_text_as_typed(self):
        broken = lambda text: text.replace("  end page", "  end pagee")          # noqa: E731
        win = self.edit_window([broken, lambda text: None])
        win.edit_text()
        self.assertEqual(len(self.editor_saw), 2)
        self.assertIn("end pagee", self.editor_saw[1])                           # the person's text, not the original
        self.assertEqual(self.writing_jobs, [])

    def test_a_preview_the_person_closes_goes_back_to_the_editor_and_writes_nothing(self):
        edit = lambda text: text.replace("if variable 4 >= 10", "if variable 4 >= 11")      # noqa: E731
        win = self.edit_window([edit, lambda text: None])
        self.FakeDialog.answer = False
        before = (Path(self.tmp.name) / "data" / "Map001.json").read_bytes()
        win.edit_text()
        self.assertEqual((Path(self.tmp.name) / "data" / "Map001.json").read_bytes(), before)
        self.assertEqual(self.writing_jobs, [])
        self.assertIn("if variable 4 >= 11", self.editor_saw[1])

    def test_a_project_that_cannot_be_read_is_a_message_and_the_editor_stays(self):
        win = self.edit_window([lambda text: text, lambda text: None])
        import shutil
        shutil.rmtree(Path(self.tmp.name) / "data")
        win.edit_text()
        self.assertEqual(self.messages[0][0], "Cannot read the project")
        self.assertEqual(len(self.editor_saw), 2)

    def test_selecting_a_file_shows_only_properties(self):
        win = self.make()
        win._selected(self.find(win.tree.root, "Map001"), None)
        self.assertIn("kind: file", win.properties.text)
        self.assertEqual((win.records.text, win.text.text), ("", ""))

    def test_a_folder_without_events_says_so(self):
        win = self.window.MainWindow()
        empty = Path(self.tmp.name) / "empty"
        empty.mkdir()
        (empty / "System.json").write_text("{}", encoding="utf-8")
        self.assertTrue(win.open_project(empty))
        self.assertEqual(win.tree.root.kids, [])

    def test_find_where_used_lists_the_uses_and_a_click_selects_the_command(self):
        win = self.make()
        win.kind.current, win.pick.typed = 1, "4"                    # variable 4
        win.find_uses()
        self.assertEqual(win.uses_heading.text, "Variable 4 is named in 2 places, in 1 file.")
        self.assertEqual(len(win.uses.rows), 2)
        self.assertIn("Control Variables: sets it", win.uses.rows[1].text)
        self.assertIn("Not searched", win.uses_notes.text)
        win._jump(1)
        self.assertEqual(win.tree.current.texts[0], "set variable 4 = game data type=0 param1=17 param2=0")   # the command, found by opening its page
        win._jump(-1)                                                   # no row chosen: nothing happens

    def test_a_page_condition_selects_its_page_and_a_new_project_clears_the_list(self):
        win = self.make()
        win.kind.current, win.pick.typed = 0, "28"                   # switch 28: the condition of page 1
        win.find_uses()
        win._jump(0)
        self.assertEqual(win.tree.current.texts[0], "page 1")
        self.assertTrue(win.open_project(self.folder))
        self.assertEqual((win.uses.rows, win._found), ([], ()))

    def test_a_number_nobody_uses_says_so(self):
        win = self.make()
        win.kind.current, win.pick.typed = 0, "999"
        win.find_uses()
        self.assertEqual(win.uses.rows, [])
        self.assertIn("was not found", win.uses_heading.text)

    def test_the_picker_lists_the_names_of_the_game_and_the_heading_uses_them(self):
        (self.folder / "System.json").write_text(json.dumps({"switches": [None, "", "Met the innkeeper"],
                                                              "variables": [None, "Gold"]}), encoding="utf-8")
        win = self.make()
        self.assertEqual(win.pick.items, ["2  Met the innkeeper"])         # unnamed ones are not listed
        win.kind.current = 1
        win._fill_choices()
        self.assertEqual(win.pick.items, ["1  Gold"])
        win.pick.typed = "1  Gold"                                          # a picked name: its number is used
        win.find_uses()
        self.assertTrue(win.uses_heading.text.startswith("Variable 1 (Gold) "), win.uses_heading.text)

    def test_text_that_is_no_number_asks_for_one(self):
        win = self.make()
        win.pick.typed = "innkeeper"
        win.uses_heading.text = "old"
        win.find_uses()
        self.assertEqual(win.uses.rows, [])
        self.assertEqual(win.uses_heading.text, "old")                      # nothing was searched

    def test_typing_in_the_search_box_searches_nothing_until_enter_or_the_button(self):
        win = self.make()
        calls = []
        win._filter_tree = calls.append
        win._search_typed("p")
        win._search_typed("power")
        self.assertEqual(calls, [])                                         # no search at each letter
        win._search_typed("")
        win._search_typed("   ")
        self.assertEqual(calls, ["", ""])                                   # an emptied box shows everything again
        win.search = types.SimpleNamespace(text=lambda: "power")
        win.run_search()
        self.assertEqual(calls[-1], "power")

    def test_the_tree_search_keeps_matching_rows_and_what_leads_to_them(self):
        win = self.make()
        win._filter_tree("innkeeper")
        map_file = self.find(win.tree.root, "Map001")
        event = self.find(map_file, "event 1")
        other = self.find(map_file, "event 3")
        self.assertEqual((map_file.hidden, event.hidden, other.hidden), (False, False, True))
        self.assertEqual([k.hidden for k in event.kids], [False, False])   # inside a match: all its pages stay
        self.assertNotIn(event.kids[0], win.tree.expanded)                  # ... but their commands are not read
        self.assertTrue(self.find(win.tree.root, "CommonEvents").hidden)
        win._filter_tree("")
        self.assertFalse(other.hidden)
        self.assertFalse(self.find(win.tree.root, "CommonEvents").hidden)

    # ------------------------------------------------------------------ change a number, undo
    class FakeDialog:
        """Stands in for the real dialog: `answer` is what the person pressed, `confirmed` the box."""
        answer, confirmed, shown = True, False, []

        def __init__(self, preview, parent=None, view=None, on_view=None):
            self.preview = preview
            type(self).shown.append(preview)

    def change_window(self, answer=True, confirmed=False):
        win = self.make()
        self.FakeDialog.answer, self.FakeDialog.confirmed, self.FakeDialog.shown = answer, confirmed, []
        self.editing.ChangeDialog = self.FakeDialog
        win._run_dialog = lambda dialog: dialog.answer
        self.messages = []
        win._inform = lambda title, text: self.messages.append((title, text))
        win.kind.current, win.pick.typed, win.new_number.text = 0, "24", lambda: self._typed
        return win

    def test_every_slow_step_goes_through_the_progress_runner_and_says_what_it_does(self):
        self._typed = "900"
        win = self.change_window()
        self.long_jobs.clear()                              # the opening of the window
        win.change_number()
        self.assertEqual(self.long_jobs, ["Preparing the preview", "Changing the project", "Opening the project"])
        said = [text for text, _, _ in self.steps]
        self.assertIn("Reading Map001.json", said)
        self.assertIn("Making the plan", said)
        self.assertIn("Writing Map001.json", said)
        self.assertIn("Checking the result", said)
        self.assertIn("Building the tree", said)
        self.assertIn(("Writing Map001.json", 1, 1), self.steps)
        self.long_jobs.clear()
        win._confirm = lambda title, text: True
        self.undo_newest(win)
        self.assertEqual(self.long_jobs, ["Reading the backups", "Putting the change back", "Opening the project"])
        self.assertIn(("Putting back Map001.json", 1, 1), self.steps)
        self.assertEqual(self.writing_jobs, ["Changing the project", "Putting the change back"])   # only these write

    def test_a_change_is_previewed_then_applied_and_the_window_shows_the_new_state(self):
        self._typed = "900"
        win = self.change_window()
        win.change_number()
        (preview,) = self.FakeDialog.shown
        self.assertEqual(preview.lines[0], "Plan: switch 24 -> 900")
        self.assertEqual(self.messages[0][0], "Changed")
        self.assertIn("Backup of the originals", self.messages[0][1])
        win.pick.typed = "900"                                      # the project was read again from disk
        win.find_uses()
        self.assertEqual(len(win.uses.rows), 2)

    def test_closing_the_preview_changes_nothing(self):
        self._typed = "900"
        win = self.change_window(answer=False)
        before = (self.folder / "Map001.json").read_bytes()
        win.change_number()
        self.assertEqual((self.folder / "Map001.json").read_bytes(), before)
        self.assertEqual(self.messages, [])

    def test_a_missing_or_bad_number_asks_for_one_and_shows_no_preview(self):
        for typed in ("", "abc", "0", "-5"):
            self._typed = typed
            win = self.change_window()
            win.change_number()
            self.assertEqual(self.FakeDialog.shown, [], typed)
        self._typed = "900"
        win = self.change_window()
        win.pick.typed = "innkeeper"                                # no old number either
        win.change_number()
        self.assertEqual(self.FakeDialog.shown, [])

    def test_a_plan_that_cannot_be_applied_is_shown_but_nothing_is_written(self):
        self._typed = "28"                                          # taken by a page condition
        win = self.change_window()
        before = (self.folder / "Map001.json").read_bytes()
        win.change_number()
        (preview,) = self.FakeDialog.shown
        self.assertFalse(preview.can_apply)
        self.assertEqual(self.messages, [])                         # nothing to report: it was never applied
        self.assertEqual((self.folder / "Map001.json").read_bytes(), before)

    def open_rows(self, win):
        """Open a page of Map001 and select its first command; the address of that row."""
        map_file = self.find(win.tree.root, "Map001")
        event = self.find(map_file, "event 1")
        page = event.kids[0]
        win._expanded(page)
        for item in (map_file, event, page):
            win.tree.expandItem(item)
        command = page.kids[0]
        win.tree.setCurrentItem(command)
        return win._trail_of(command)

    def test_after_a_change_the_same_rows_are_open_and_the_same_row_selected(self):
        self._typed = "900"
        win = self.change_window()
        trail = self.open_rows(win)
        self.assertEqual(len(trail), 4)
        win.change_number()
        current = win.tree.current
        self.assertEqual(win._trail_of(current), trail)
        self.assertEqual(win.tree.scrolled, current)
        map_file = self.find(win.tree.root, "Map001")
        event = self.find(map_file, "event 1")
        self.assertTrue(all(item.is_expanded for item in (map_file, event, event.kids[0])))
        self.assertFalse(self.find(win.tree.root, "CommonEvents").is_expanded)
        win._confirm = lambda title, text: True
        self.undo_newest(win)                                           # undo keeps the place too
        self.assertEqual(win._trail_of(win.tree.current), trail)
        self.assertTrue(self.find(win.tree.root, "Map001").is_expanded)

    def test_rows_that_were_closed_stay_closed_although_qt_opens_the_rows_above_a_scrolled_to_row(self):
        self._typed = "900"
        win = self.change_window()
        map_file = self.find(win.tree.root, "Map001")
        event = self.find(map_file, "event 1")
        page = event.kids[0]
        win._expanded(page)
        win.tree.expandItem(page)                                       # the page is open, the rows above it are not
        win.tree.setCurrentItem(page.kids[0])
        win.change_number()
        map_file = self.find(win.tree.root, "Map001")
        event = self.find(map_file, "event 1")
        self.assertEqual([map_file.is_expanded, event.is_expanded, event.kids[0].is_expanded], [False, False, True])

    def test_rows_of_one_parent_that_look_alike_get_different_addresses(self):
        win = self.make()
        from rpg_story_adjuster.explore import Node as node
        twins = [node("when", "Map001.json", number=0), node("when", "Map001.json", number=0)]
        parent = self.tree_part.QTreeWidgetItem(["p", ""])
        win._fill(parent, twins, ())
        trails = [win._trail_of(kid) for kid in parent.kids]
        self.assertEqual(len(set(trails)), 2)

    def test_a_page_that_was_read_and_closed_is_read_again_before_the_search(self):
        win = self.make()
        trail = self.open_rows(win)
        page = self.find(self.find(win.tree.root, "Map001"), "event 1").kids[0]
        page.is_expanded = False                                      # closed again, its commands stay read
        place = win._place()
        self.assertIn(trail[:3], place[3])
        self.assertNotIn(trail[:3], place[0])
        win.open_project(str(self.folder), keep_place=False)
        win._restore_place((place[0], None, "", place[3]))
        again = self.find(self.find(win.tree.root, "Map001"), "event 1").kids[0]
        self.assertTrue(again.kids and not again.is_expanded)

    def test_the_selected_page_is_read_before_the_search_is_applied(self):
        win = self.make()
        trail = self.open_rows(win)
        events = []
        real_row_at = win._row_at
        win._row_at = lambda t: (events.append("read"), real_row_at(t))[1]

        class Search:
            def text(self):
                return "innkeeper"

            def setText(self, text):
                events.append("search")

            def clear(self):
                pass
        win.search = Search()
        place = win._place()
        self.assertEqual(place[2], "innkeeper")
        win.open_project(str(self.folder), keep_place=False)
        events.clear()
        win._restore_place(place)
        self.assertLess(events.index("read"), events.index("search"))
        self.assertEqual(win._trail_of(win.tree.current), trail)

    def test_a_word_typed_but_not_searched_is_not_applied_when_the_tree_is_read_again(self):
        win = self.make()
        self.open_rows(win)
        calls = []
        win._filter_tree = calls.append
        boxes = []                                                        # what is written back into the search box
        win.search = types.SimpleNamespace(text=lambda: "zzzz-no-match", setText=boxes.append, clear=lambda: None)
        place = win._place()                                              # a draft in the box, nothing searched
        self.assertEqual((place[2], place[4]), ("zzzz-no-match", ""))
        win._restore_place(place)
        self.assertEqual(calls, [], "a draft was searched after Apply or Undo")
        self.assertEqual(boxes, ["zzzz-no-match"])                        # ... but the box gets the draft back
        win._applied_search = "innkeeper"                                 # searched earlier, and a new word started
        place = win._place()
        self.assertEqual((place[2], place[4]), ("zzzz-no-match", "innkeeper"))
        win._restore_place(place)
        self.assertEqual(calls, ["innkeeper"])                            # the box keeps the draft, the tree the search
        self.assertEqual(boxes, ["zzzz-no-match", "zzzz-no-match"])

    def test_the_edit_button_names_what_will_be_edited(self):
        win = self.make()
        map_file = self.find(win.tree.root, "Map001")
        event = self.find(map_file, "event 1")
        for item, word in ((map_file, "file"), (event, "event"), (event.kids[0], "page")):
            win._selected(item, None)
            self.assertTrue(win.edit_text_button.enabled)
            self.assertEqual((win.edit_text_button.label, win.edit_text_action.label), (f"Edit text of this {word}\u2026",) * 2)
            self.assertEqual(win._page.scope, word)
        win._selected(None, None)
        self.assertFalse(win.edit_text_button.enabled)

    def test_a_row_that_is_gone_after_a_change_falls_back_to_the_page_it_was_in(self):
        win = self.change_window()
        trail = self.open_rows(win)
        place = win._place()
        gone = place[1][:-1] + (("command", "Map001.json", 0, (999, 1000)),)
        win.open_project(str(self.folder), keep_place=False)
        self.assertIsNone(win.tree.current)           # a plain open starts at the top
        win._restore_place((place[0], gone, "", place[3]))
        self.assertEqual(win._trail_of(win.tree.current), trail[:-1])

    def test_opening_another_project_does_not_carry_the_old_rows_over(self):
        win = self.change_window()
        self.open_rows(win)
        win.open_project(str(self.folder))
        self.assertEqual(win.tree.expanded, [])
        self.assertIsNone(win.tree.current)

    def test_undo_asks_first_and_puts_the_files_back(self):
        self._typed = "900"
        win = self.change_window()
        before = (self.folder / "Map001.json").read_bytes()
        win.change_number()
        self.assertNotEqual((self.folder / "Map001.json").read_bytes(), before)
        asked = []
        win._confirm = lambda title, text: asked.append(text) or False
        self.undo_newest(win)                                       # "No": nothing happens
        self.assertIn("switch 24 -> 900", asked[0])
        self.assertNotEqual((self.folder / "Map001.json").read_bytes(), before)
        win._confirm = lambda title, text: True
        self.undo_newest(win)
        self.assertEqual((self.folder / "Map001.json").read_bytes(), before)
        self.assertEqual(self.messages[-1][0], "Undone")
        self.messages.clear()
        self.undo_newest(win)                                       # nothing left to put back: the list is shown, nothing happens
        self.assertEqual(self.messages, [])
        self.assertFalse(any(row.can_put_back for row in self.FakeBackups.shown[0]))

    class FakeBackups:
        """Stands in for the list of backups: `pick` is the index of the row the person puts back (None: Close)."""
        pick, shown = None, []                 # pick "newest": what the real list selects, the last change that was not put back

        def __init__(self, rows, parent=None):
            type(self).shown.append(list(rows))
            pick = self.pick
            if pick == "newest":
                pick = next((i for i, row in enumerate(rows) if row.undoable), None)    # the row the list selects
                if pick is not None and not rows[pick].can_put_back:
                    pick = None                                  # its button is off: the person can only read why
            self.chosen = rows[pick] if pick is not None else None
            self.answer = pick is not None

    def undo_newest(self, win):
        """What the person does to undo the last change: Edit, Undo and backups, then the button."""
        self.editing.BackupsDialog = self.FakeBackups
        self.FakeBackups.pick, self.FakeBackups.shown = "newest", []
        win.undo_and_backups()

    class FakeFiles:
        """Stands in for the picker of files: `pick` is the list of names that were ticked."""
        pick, shown, answer = [], [], True

        def __init__(self, files, parent=None, preselected=()):
            type(self).shown.append((list(files), tuple(preselected)))
            self.chosen = list(self.pick)
            self.deleted = []
            type(self).last = self

        def deleteLater(self):
            self.deleted.append(True)

    def several_window(self, pick):
        win = self.change_window()
        self.editing.FilesDialog = self.FakeFiles
        self.FakeFiles.pick, self.FakeFiles.shown = pick, []
        return win

    def test_several_files_are_edited_previewed_and_applied_as_one_change(self):
        win = self.several_window(["Map001.json", "CommonEvents.json"])
        asked = []

        def tabs(texts, typed):
            asked.append((list(typed), [t.scope for t in texts]))
            edited = dict(typed)
            edited["Map001.json"] = edited["Map001.json"].replace("if variable 4 >= 10", "if variable 4 >= 11")
            edited["CommonEvents.json"] = edited["CommonEvents.json"].replace("change gold += 100", "change gold += 250")
            return edited
        win._run_texts_editor = tabs
        before = {p.name: p.read_bytes() for p in self.folder.glob("*.json")}
        win.edit_several_files()
        self.assertEqual(asked, [(["Map001.json", "CommonEvents.json"], ["file", "file"])])
        after = {p.name: p.read_bytes() for p in self.folder.glob("*.json")}
        self.assertEqual({n for n in before if before[n] != after[n]}, {"Map001.json", "CommonEvents.json"})
        self.assertEqual(self.messages[-1][0], "Changed")
        win._confirm = lambda title, text: True
        self.undo_newest(win)                                           # one Undo puts both back
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.glob("*.json")}, before)

    def test_a_finished_picker_is_given_back_to_qt_after_its_answer_was_read(self):
        win = self.several_window(["Map001.json"])
        win._run_texts_editor = lambda texts, typed: None
        win.edit_several_files()
        self.assertEqual(self.FakeFiles.last.deleted, [True])
        self.assertEqual(self.statusbar_text(win), "Nothing was changed.")

    def statusbar_text(self, win):
        return win.statusBar().last

    def test_closing_the_tabs_or_the_picker_changes_nothing(self):
        before = {p.name: p.read_bytes() for p in self.folder.glob("*.json")}
        win = self.several_window([])
        win.edit_several_files()                                        # nothing ticked
        win = self.several_window(["Map001.json"])
        win._run_texts_editor = lambda texts, typed: None               # the tabs were closed
        win.edit_several_files()
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.glob("*.json")}, before)
        self.assertEqual(win.statusBar().last, "Nothing was changed.")

    def test_a_refused_preview_returns_to_the_tabs_with_what_was_typed(self):
        win = self.several_window(["Map001.json", "Troops.json"])
        seen = []

        def tabs(texts, typed):
            seen.append(dict(typed))
            if len(seen) == 1:
                broken = dict(typed)
                broken["Troops.json"] = "not a text of this program"
                return broken
            return None                                                 # second time: give up
        win._run_texts_editor = tabs
        win.edit_several_files()
        self.assertEqual(len(seen), 2)
        self.assertEqual(seen[1]["Troops.json"], "not a text of this program")     # still there
        self.assertEqual(len(self.FakeDialog.shown), 1)                 # the refused preview was shown, then back to the tabs
        self.assertFalse(self.FakeDialog.shown[0].can_apply)

    def test_the_picker_starts_with_the_file_of_the_selected_row(self):
        win = self.several_window([])
        win._selected(self.path(win, "Map001", "event 1", "page 1"), None)
        win.edit_several_files()
        files, preselected = self.FakeFiles.shown[0]
        self.assertEqual(preselected, ("Map001.json",))
        self.assertEqual([name for name, _ in files], ["CommonEvents.json", "Map001.json", "Troops.json"])

    class FakeSearch:
        """Stands in for the search dialog: `script` is a list of requests (None: Close), one for each time it opens."""
        script, opened, deleted = [], [], []

        def __init__(self, texts, parent=None, request=None):
            type(self).opened.append((dict(texts), request))
            self.request = type(self).script.pop(0)
            self.answer = self.request is not None
            self.place, self.state = None, self.request
            if isinstance(self.request, tuple):                      # ("place", match, state): "Show in the tree"
                _, self.place, self.state = self.request
                self.request, self.answer = None, False

        def deleteLater(self):
            type(self).deleted.append(True)

    def text_project_window(self, script):
        from tests import fixtures
        data = fixtures.project_data()
        talk = [fixtures.command(101, ["", 0, 0, 2, "Elsie"]), fixtures.command(401, ["Hello Elsie!"]),
                fixtures.command(0, [])]
        data["Map001.json"]["events"][2]["pages"][0]["list"] = talk
        data["CommonEvents.json"][1]["list"] = [fixtures.command(108, ["ask Elsie"]), fixtures.command(0, [])]
        fixtures.write_project(self.folder, data)
        win = self.change_window()
        self.editing.SearchDialog = self.FakeSearch
        self.FakeSearch.script, self.FakeSearch.opened, self.FakeSearch.deleted = list(script), [], []
        return win

    def test_find_and_replace_changes_several_files_in_one_change_and_one_undo(self):
        vm = self.window.viewmodel
        win = self.text_project_window([vm.SearchRequest("Elsie", "Bob", match_case=True)])
        before = {p.name: p.read_bytes() for p in self.folder.glob("*.json")}
        win.find_and_replace()
        texts = self.FakeSearch.opened[0][0]
        self.assertEqual(list(texts), ["CommonEvents.json", "Map001.json", "Troops.json"])
        after = {p.name: p.read_bytes() for p in self.folder.glob("*.json")}
        self.assertEqual({n for n in before if before[n] != after[n]}, {"CommonEvents.json", "Map001.json"})
        self.assertIn(b"Hello Bob!", after["Map001.json"])
        top = self.FakeDialog.shown[0].lines[:3]                          # the summary above the diff
        self.assertEqual(top[0], 'Find and replace: "Elsie" -> "Bob" (match case)')
        self.assertEqual(top[2], "Would really change: 2 command lists in 2 files: CommonEvents.json (1), Map001.json (1).")
        self.assertEqual(top[1], "Ticked: 2 places in 2 files: CommonEvents.json (1), Map001.json (1).")
        self.assertIn(b'"Elsie"', after["Map001.json"])                  # the speaker is not a text line: left alone
        self.assertEqual(self.messages[-1][0], "Changed")
        self.assertEqual(self.FakeSearch.deleted, [True])
        win._confirm = lambda title, text: True
        self.undo_newest(win)
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.glob("*.json")}, before)

    class _Plan:
        """What the summary reads of a plan: the changed lists, each with its file."""
        def __init__(self, *files):
            self.changes = tuple(type("C", (), {"file": f})() for f in files)

    def test_the_summary_counts_the_ticked_places_and_takes_the_changes_from_the_plan(self):
        vm = self.window.viewmodel
        texts = {"A.json": "      |Elsie, Elsie|\n      |Elsie|", "B.json": "      |none|"}
        every = vm.replace_summary(texts, vm.SearchRequest("elsie", "Bob", whole_word=True),
                                   self._Plan("A.json", "A.json"))
        self.assertEqual(every[:3], ('Find and replace: "elsie" -> "Bob" (whole word)',
                                     "Ticked: 3 places in 1 file: A.json (3).",
                                     "Would really change: 2 command lists in 1 file: A.json (2)."))
        first = vm.search_texts(texts, vm.SearchRequest("elsie")).matches[0]
        some = vm.replace_summary(texts, vm.SearchRequest("elsie", "", skip=frozenset({first.key})),
                                  self._Plan("A.json"))
        self.assertEqual(some[1:3], ("Ticked: 2 places in 1 file: A.json (2).",
                                     "Would really change: 1 command list in 1 file: A.json (1)."))

    def test_a_place_the_parser_ignores_is_not_counted_as_a_change(self):
        vm = self.window.viewmodel
        texts = {"A.json": "    wait 3", "B.json": "      |wait|"}
        lines = vm.replace_summary(texts, vm.SearchRequest("wait", " wait", everywhere=True), self._Plan("B.json"))
        self.assertEqual(lines[1:3], ("Ticked: 2 places in 2 files: A.json (1), B.json (1).",
                                      "Would really change: 1 command list in 1 file: B.json (1)."))

    def test_a_replacement_equal_to_the_text_is_refused_as_nothing_to_change(self):
        vm = self.window.viewmodel
        texts = {"A.json": "      |Elsie|"}
        with self.assertRaises(self.tree_part.ProjectError):
            vm.replaced_texts(texts, vm.SearchRequest("Elsie", "Elsie"))
        self.assertEqual(vm.replaced_texts(texts, vm.SearchRequest("Elsie", "Bob")), {"A.json": "      |Bob|"})

    def test_show_in_the_tree_selects_the_page_and_the_next_opening_has_the_search_back(self):
        vm = self.window.viewmodel
        state = vm.SearchRequest("Elsie", "Bob", skip=frozenset())
        win = self.text_project_window([None])
        texts = vm.printed_texts(win.loaded)
        match = vm.search_texts(texts, vm.SearchRequest("Elsie")).matches[0]
        self.FakeSearch.script = [("place", match, state), None]
        routes = []
        win._select_route = routes.append
        win.find_and_replace()                                       # the person chose "Show in the tree"
        self.assertEqual(routes, [vm.locate_place(win.loaded, match.file, match.owner, match.page)])
        self.assertIsNotNone(routes[0])
        self.assertIn("Showing", win.statusBar().last)
        win.find_and_replace()                                       # opened again: as it was left, texts not printed again
        self.assertEqual([opened[1] for opened in self.FakeSearch.opened], [None, state])
        self.assertIs(win._printed[0], win.loaded)

    def test_an_empty_word_clears_the_kept_search_and_a_failed_apply_ends_the_flow(self):
        vm = self.window.viewmodel
        kept = vm.SearchRequest("Elsie", "Bob")
        win = self.text_project_window([("place", None, kept), None])
        win._show_place = lambda match: None
        win.find_and_replace()
        self.assertEqual(win._last_search, kept)
        self.FakeSearch.script = [("place", None, vm.SearchRequest(""))]      # cleared the word, then closed
        win.find_and_replace()
        self.assertIsNone(win._last_search)
        # a failed Apply reads the project again: nothing of the old search may be used for another round
        win = self.text_project_window([vm.SearchRequest("Elsie", "Bob"), vm.SearchRequest("Elsie", "Bob")])
        real = vm.apply_text_change
        vm.apply_text_change = lambda preview, progress=None: type("O", (), {"ok": False, "lines": ["failed"]})()
        try:
            win.find_and_replace()
        finally:
            vm.apply_text_change = real
        self.assertEqual(len(self.FakeSearch.opened), 1, "the search came back after a failed Apply")
        self.assertIsNone(win._last_search)

    def test_every_match_of_merged_and_repeated_owners_is_found_in_the_tree(self):
        """The printed matches go through `locate_place` against the real tree (events 5 A, 5 A, 5 B in one map)."""
        import copy
        from tests import fixtures
        vm = self.window.viewmodel
        data = fixtures.project_data()
        events = data["Map001.json"]["events"]
        template = events[1]
        made = []
        for name in ("A", "A", "B"):
            event = copy.deepcopy(template)
            event["id"], event["name"] = 5, name
            event["pages"][0]["list"] = [fixtures.command(108, [f"go {name}"]), fixtures.command(0, [])]
            event["pages"][1]["list"] = [fixtures.command(108, [f"go {name} again"]), fixtures.command(0, [])]
            made.append(event)
        data["Map001.json"]["events"] = [None, events[1], events[2], None, None] + made
        fixtures.write_project(self.folder, data)
        win = self.change_window()
        texts = vm.printed_texts(win.loaded)
        found = vm.search_texts(texts, vm.SearchRequest("go ")).matches
        self.assertEqual(len(found), 6)
        file_node = next(n for n in win.loaded.tree if n.title == "Map001.json")
        seen = []
        for match in found:
            route = vm.locate_place(win.loaded, match.file, match.owner, match.page, match.owner_slot, match.page_slot)
            self.assertIsNotNone(route, match)
            node = file_node.children[route[1]]
            self.assertEqual(node.title, f"event 5 ({match.text.strip()[4]})")        # the right row (A or B)
            self.assertEqual(len(route), 3)
            seen.append(route[1:])
        self.assertEqual(seen, [(2, 0), (2, 1), (2, 2), (2, 3), (3, 0), (3, 1)])        # A's four pages, then B's two

    def test_a_page_that_is_gone_is_not_reported_as_shown(self):
        win = self.text_project_window([None])
        win._select_route = lambda route: None
        win._show_place(textsearch.Match("Map001.json", 1, 0, 1, "x", 'event 3 · page 9', 3, 9, 1, 9))
        self.assertIn("(its page 9 is not there any more)", win.statusBar().last)
        win._show_place(textsearch.Match("Map001.json", 1, 0, 1, "x", 'event 3 · page 1', 3, 1, 1, 0))
        self.assertNotIn("not there any more", win.statusBar().last)

    def test_a_place_that_is_no_longer_in_the_tree_says_so(self):
        win = self.text_project_window([None])
        match = textsearch.Match("Map001.json", 1, 0, 1, "x", "event 99 · page 1", 99, 1)
        win._select_route = lambda route: self.fail("selected a place that is not there")
        win._show_place(match)
        self.assertIn("is not shown in the tree", win.statusBar().last)

    def test_locate_place_finds_events_pages_and_common_events(self):
        vm = self.window.viewmodel
        win = self.text_project_window([None])
        tree = win.loaded.tree
        names = [node.title for node in tree]
        self.assertEqual(vm.locate_place(win.loaded, "Map001.json", 3, 1, 1, 0), (names.index("Map001.json"), 1, 0))
        self.assertEqual(vm.locate_place(win.loaded, "CommonEvents.json", 1, 0), (names.index("CommonEvents.json"), 0))
        self.assertEqual(vm.locate_place(win.loaded, "Map001.json", 3, 9, 1, 0), (names.index("Map001.json"), 1))   # nearest
        self.assertIsNone(vm.locate_place(win.loaded, "Map001.json", 3, 1, owner_slot=5))                  # no such row
        self.assertIsNone(vm.locate_place(win.loaded, "Map001.json", 3, 1, owner_slot=0))                  # row 0 is event 1
        self.assertIsNone(vm.locate_place(win.loaded, "Map001.json", 77, 1))
        self.assertIsNone(vm.locate_place(win.loaded, "Nowhere.json", 1, 1))

    def test_unticked_places_stay_and_closing_changes_nothing(self):
        vm = self.window.viewmodel
        win = self.text_project_window([None])
        before = {p.name: p.read_bytes() for p in self.folder.glob("*.json")}
        win.find_and_replace()
        self.assertEqual({p.name: p.read_bytes() for p in self.folder.glob("*.json")}, before)
        self.assertEqual(win.statusBar().last, "Nothing was changed.")
        texts = self.FakeSearch.opened[0][0]
        skip = {m.key for m in vm.search_texts(texts, vm.SearchRequest("Elsie")).matches if m.file == "Map001.json"}
        win = self.text_project_window([vm.SearchRequest("Elsie", "Bob", skip=frozenset(skip))])
        win.find_and_replace()
        after = {p.name: p.read_bytes() for p in self.folder.glob("*.json")}
        self.assertEqual({n for n in before if before[n] != after[n]}, {"CommonEvents.json"})

    def test_a_refused_replacement_returns_to_the_search_as_it_was(self):
        vm = self.window.viewmodel
        bad = vm.SearchRequest("Elsie", "line one\nline two")
        win = self.text_project_window([bad, None])
        win.find_and_replace()
        self.assertEqual(len(self.FakeSearch.opened), 2)
        self.assertEqual(self.FakeSearch.opened[1][1], bad)                    # the same search again
        self.assertEqual(self.messages[-1][0], "Cannot replace")
        self.assertEqual(self.FakeDialog.shown, [])

    def test_find_and_replace_says_so_when_there_is_nothing_to_search(self):
        win = self.change_window()
        win.loaded = None
        win.find_and_replace()
        win2 = self.change_window()
        win2.loaded = type("L", (), {"empty": True})()
        win2.find_and_replace()
        self.assertEqual(self.messages[-1][0], "Nothing to search")

    def test_short_files_names_the_first_ones_and_counts_the_rest(self):
        short = self.window.viewmodel.short_files
        self.assertEqual(short([]), "")
        self.assertEqual(short(["A.json"]), "A.json")
        self.assertEqual(short(["A", "B", "C", "D"]), "A, B, C, D")                  # "and 1 more" would save nothing
        self.assertEqual(short(["A", "B", "C", "D", "E"]), "A, B, C and 2 more")
        self.assertEqual(short([f"M{n}" for n in range(102)]), "M0, M1, M2 and 99 more")
        self.assertEqual(short(["A", "B", "C"], shown=1), "A and 2 more")

    def test_a_number_change_of_many_files_is_described_short_after_apply(self):
        vm = self.window.viewmodel
        names = [f"Map{n:03}.json" for n in range(9)]
        real = vm.change.apply_plan
        vm.change.apply_plan = lambda *a, **k: {"files": names, "numbers": 9, "splits": 0, "folder": "b"}
        try:
            preview = type("P", (), {"folder": self.folder, "plan": type("Pl", (), {"left": (), "incomplete": ()})(),
                                     "parts": None})()
            outcome = vm.apply_change(preview, True)
        finally:
            vm.change.apply_plan = real
        self.assertEqual(outcome.lines[0], "Done: 9 numbers changed in 9 files (Map000.json, Map001.json, "
                                           "Map002.json and 6 more).")

    def test_a_long_change_is_described_short_in_the_backups_and_after_apply(self):
        vm = self.window.viewmodel
        names = [f"Map{n:03}.json" for n in range(102)]
        row = vm._row(self.folder, {"operation": "op", "created": "2026-12-18T20:05:00", "kind": "text",
                                    "status": "applied", "files": {n: {} for n in names},
                                    "lists_per_file": {n: 1 for n in names}}, {})
        self.assertIn("Changed 102 files: Map000.json, Map001.json, Map002.json and 99 more.", row.detail)
        self.assertEqual(row.what, "your text edit in Map000.json, Map001.json, Map002.json and 99 more")
        self.assertEqual(row.files, tuple(names))                                 # the full list stays in the row

    def test_the_list_of_backups_puts_back_the_change_that_was_chosen(self):
        self._typed = "900"
        win = self.change_window()
        before = (self.folder / "Map001.json").read_bytes()
        self.editing.BackupsDialog = self.FakeBackups
        self.FakeBackups.shown = []
        win.change_number()
        self.messages.clear()
        self.FakeBackups.shown, self.FakeBackups.pick = [], None
        win.undo_and_backups()                                            # Close: nothing happens
        self.assertEqual([r.what for r in self.FakeBackups.shown[0]], ["switch 24 -> 900"])
        self.assertNotEqual((self.folder / "Map001.json").read_bytes(), before)
        self.assertEqual(self.messages, [])
        self.FakeBackups.pick = 0
        asked = []
        win._confirm = lambda title, text: asked.append(text) or False
        win.undo_and_backups()                                            # chosen, but "No" when asked
        self.assertIn("switch 24 -> 900", asked[0])
        self.assertNotEqual((self.folder / "Map001.json").read_bytes(), before)
        win._confirm = lambda title, text: True
        win.undo_and_backups()
        self.assertEqual((self.folder / "Map001.json").read_bytes(), before)
        self.assertEqual(self.messages[-1][0], "Undone")

    def test_the_list_of_backups_says_so_when_there_is_nothing_or_it_cannot_be_read(self):
        win = self.change_window()
        self.editing.BackupsDialog = self.FakeBackups
        win.undo_and_backups()
        self.assertEqual(self.messages[-1][0], "No backups yet")
        real = self.window.viewmodel.backup_rows
        self.window.viewmodel.backup_rows = lambda path: self.window.viewmodel.BackupList(problem="newer tool")
        try:
            win.undo_and_backups()
        finally:
            self.window.viewmodel.backup_rows = real
        self.assertEqual(self.messages[-1], ("Cannot read the backups", "newer tool"))

    def test_titles_do_not_claim_nothing_changed_when_a_change_fails_and_unreadable_backups_are_shown(self):
        self._typed = "900"
        win = self.change_window()
        real = self.window.viewmodel.apply_change
        self.window.viewmodel.apply_change = lambda preview, confirm, progress=None: self.window.viewmodel.Outcome(False, ("x",))
        try:
            win.change_number()
        finally:
            self.window.viewmodel.apply_change = real
        self.assertEqual(self.messages[-1][0], "The change failed")
        manifest_root = next(self.folder.rglob("manifest.json"), None)
        self.assertIsNone(manifest_root)                              # nothing was written in this test
        real_rows = self.window.viewmodel.backup_rows
        self.window.viewmodel.backup_rows = lambda path: self.window.viewmodel.BackupList(problem="newer tool")
        try:
            self.undo_newest(win)
        finally:
            self.window.viewmodel.backup_rows = real_rows
        self.assertEqual(self.messages[-1], ("Cannot read the backups", "newer tool"))

    def test_the_colour_choice_is_remembered_and_nonsense_is_ignored(self):
        from rpg_story_window import settings
        win = self.make()
        self.assertEqual(win.theme_choice, "auto")
        win.set_theme("dark")
        self.assertEqual((win.theme_choice, settings.get("editor_theme")), ("dark", "dark"))
        win.set_theme("purple")
        self.assertEqual((win.theme_choice, settings.get("editor_theme")), ("dark", "dark"))
        self.assertEqual(self.make().theme_choice, "dark")                # the next window starts with it

    def test_the_view_is_changed_remembered_and_checked(self):
        from rpg_story_window import settings, viewsettings
        win = self.make()
        self.assertEqual(win.view, viewsettings.View())
        seen = []
        win._inform = lambda title, text: seen.append(title)
        shown = win.set_view(wrap=True, numbers=True, font_family="Consolas", font_size=14, theme="dark")
        self.assertEqual(shown, viewsettings.View("dark", "Consolas", 14, True, True))
        self.assertEqual(self.make().view, shown)                          # the next window starts with it
        self.assertEqual(win.set_view(font_size="big", theme="purple"), shown)      # bad values change nothing
        self.assertEqual(seen, [])

    def test_zoom_steps_reset_and_the_end_stops(self):
        from rpg_story_window import viewsettings
        win = self.make()
        win.zoom_text(1)
        self.assertEqual(win.view.font_size, 11)                           # the stand-in's system size is 10
        win.zoom_text(1)
        win.zoom_text(-1)
        self.assertEqual(win.view.font_size, 11)
        win.zoom_text(0)
        self.assertEqual(win.view.font_size, 0)
        win.set_view(font_size=viewsettings.MAX_SIZE)
        win.zoom_text(1)
        self.assertEqual(win.view.font_size, viewsettings.MAX_SIZE)

    def test_a_view_that_cannot_be_saved_is_told_once(self):
        import os
        win = self.make()
        seen = []
        win._inform = lambda title, text: seen.append((title, text))
        blocker = Path(self.config.name) / "blocker"
        blocker.write_text("x", encoding="utf-8")
        os.environ["RPGSA_CONFIG"] = str(blocker / "inner")
        win.set_view(wrap=True)
        win.set_view(numbers=True)
        win.zoom_text(1)
        self.assertEqual([title for title, _ in seen], ["Not remembered"])
        self.assertTrue(win.view.wrap and win.view.numbers)                 # kept for this run


if __name__ == "__main__":
    unittest.main()
