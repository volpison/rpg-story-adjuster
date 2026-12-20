# Architecture

How the code is organised. Follow [the conventions](../../CONVENTIONS.md): one reason to change per file, pure logic apart from the machine, one boundary to the outside world. This page describes the plan; each phase of the [roadmap](../../ROADMAP.md) fills in its part, and the page is updated in the same pull request.

## Layers

```
  command line            thin: parses arguments, prints reports, asks before writing
        │
  plan / apply            decides what to change, and writes it with backup, rollback and proof
        │
  scan, print, parse      pure rules built on the command table: data in, data out
        │
  command table + model   the single source of truth for where an ID can hide
        │
  boundary                the only code that reads or writes the game's files
```

* The **command table** says, for each MZ command code, the role of every parameter (switch, variable, operand, text, script, raw). Scanning, printing and parsing all read it. A code the table does not know is kept as a raw node and never scanned or rewritten.
* The **boundary** reads `data/*.json` and writes only the bytes of an edited value. It is the one place that knows about files, encodings and the MZ file layout.
* Everything above the boundary works on plain data and needs no disk, so it is tested without one.

The full chain from file to readable text and back, with the planned modules and the round-trip contracts, is on [the pipeline page](pipeline.md).

## Folders

```
rpg_story_adjuster/   the package (flat modules; the core has no dependencies)
tests/                unittest tests, mirroring the package
docs/                 user guide and technical pages
rpg_story_window/    the window (PySide6; writes only through `apply`); the core never imports it
scripts/              the docs check and the version script (Node, no dependencies); make_roadmap_svg.py draws docs/roadmap.svg from ROADMAP.md; time_phases.py times the steps of a change on a real project (read-only)
```

Modules appear with their phase. Present:

* `commands/table.py`: the command table.
* `span.py`: a strict JSON reader that also returns the byte range of every scalar, and on request of every object and array. Pure.
* `fastjson.py`: the fast way to the same answers. `load` reads a file with Python's C reader under the strictness of `span` (duplicate keys, NaN, control characters, bad escapes or UTF-8, trailing data, nesting over 64); `locate` finds the byte range of a few wanted values by decoding past the siblings that are not on the way. `tests/test_fastjson.py` compares it with `tests/reference_span.py` / `reference_patch.py` (copies of the old, slow code) on generated and damaged files. Pure.
* `patch.py`: `patch_ints(raw, patches)` replaces whole numbers in a file's bytes (and `patch_lists` whole command lists, both through `fastjson`) and, before returning, re-reads the result and proves that only the patched values changed. Pure.
* `jsonio.py`: the boundary. Reads a file's bytes and writes them back through a temporary file in the same folder, so a crash or a locked file never leaves half a file.

* `model.py`: `Record` (a command as the file has it), `CommandList`, `Problem`, `Walk`. Frozen data; a place is a JSON path, the same one the patcher uses.
* `walker.py`: every command list in already-parsed JSON (map event pages and their autonomous movement routes, common events, troop pages, and the route inside each Set Movement Route command) and the IDs outside command lists (`Slot`: page conditions, troop page switches, common event trigger switches, enemy action switches). Pure. A broken entry becomes a `Problem` and is skipped; the rest is still read.
* `project.py`: the boundary for reading a data folder (finds the event files, parses them, reports files it cannot read). Reads only. `map_names` reads `MapInfos.json` for display (name and path of each map, tolerant of a missing or odd file, parents in a loop or missing end the path); `viewmodel.with_map_rows` adds a display-only row (kind `map without events`) to the window's tree for a listed map that has no events or no file (not to the core `build_tree`, which the command line uses); it is not part of a snapshot or a plan, nothing is written back, and `expanded`, `scrollX`, `scrollY` are not read.

* `textsearch.py`: find and replace in printed texts (`{file: text}`), pure. `find` lists every `Match` (file, line, columns, place as `event 3 "Name" · page 1`) in the text lines (`|...|`) or, with `everywhere`, in every line that is not a header, a `#` line or a line that names a file, event, common event, troop or page; `replace` returns the texts that change, taking the replacement literally. The needle is escaped, never a pattern.
* `strings.py`: switch and variable references inside script text (`$gameSwitches.value(10)`) and message text (`\V[10]`), with comment/string context. Pure.
* `commands/table.py` also holds the movement route steps (`ROUTE_STEPS`: Switch ON, Switch OFF, Script); route step codes are a separate number space from command codes.
* `scan.py`: where is switch or variable N used. Reads each command's slots through the table's roles; reports hits, ranges that contain the ID, and coverage (what was not looked at). Pure. Each command list is read once, for every ID at once (`_facts`, kept in the list's `memo`; a read that reuses a file's walk reuses its lists and so their facts), and a scan looks `N` up in each list's facts. `tests/reference_scan.py` is a frozen copy of the reader that looks at every command for one ID; `tests/test_scan_index.py` requires the same result from both.
* `speed.py`: `without_gc`, which keeps Python's cycle collector off while a big project is read, scanned or planned (it re-walks everything built so far and took about half of the time; the data has no cycles).
* `report.py`: a scan result as lines of text. Pure.
* `plan.py`: a plan to give numbers new numbers: the `Change`s (each a JSON path to one whole number, ready for `IntPatch`), the `Split`s (a Control Switches / Variables range that contains an old number becomes several commands) with the new command lists (`patches`, for `patch_lists`, the number edits inside them already made; `int_changes` are the rest), what is `Left` (scripts, messages it cannot edit, a range in a list that cannot be rebuilt), the conflicts, the file signatures. Pure; changes nothing.
* `project.py` also has `read_snapshot` (the walk, the sha256 of the very bytes parsed for every event file read plus `System.json`, which the limits come from, and the game's switch and variable limits). Each file is read once, so what was parsed and what was hashed cannot differ. `read_parts` gives one `Part` per file (checksum, parsed value, walk, problems); given the parts of an earlier read it hashes every file again but parses only the files whose checksum changed. `apply_plan(previous=...)` and the window's `load`/`preview_change` use it.
* `apply.py`: the only module that writes to a game project. `apply_plan` (signature check, in-memory patch with proof, backup inside the data folder, per-file atomic write, rollback on failure, rescan check) and `undo_operation` (restore from the backup, only when the files are still as the operation left them). The backup's `manifest.json` is a versioned data format. A lock file allows one apply or undo at a time. `apply_text_plan` carries a `TextPlan` into the project (kind `text`); its check after writing is `textverify.py` (reads only). The shared steps live in `_run`; an operation supplies a `_Job` (what to check, how to make the new bytes, how to prove them), so a new kind of operation does not copy the safety code.
* `blocks.py`: command lists as blocks. `lift` (records to a tree of `Command`, `Block`, `Section` and `Raw` nodes, by the block rules of the command table) and `lower` (back to records, with the indent derived). A list that does not follow the rules is kept as raw nodes, never repaired. Pure; reads and writes nothing.
* `check.py`: the round-trip gates (R1, R2, R2b) run on a whole project, read-only; reports what was kept raw and which block shapes were seen.
* `fingerprint.py`: `lists_fingerprint(name, value)`, a SHA-256 over the command lists of one data file (their place and their JSON), nothing else. `print` writes it as the `#! base` line; `apply-text` will recompute it from the project. Pure.
* `printer.py`: command lists as text (the syntax page). Pure. First version: every command is a `raw` line, with the block words (`else`, `when N`, `end if` ...) and `|text|` lines; a form is used only if the text says exactly what the records say, otherwise the line, or the whole list, is `raw`. The names of the text format (`textformat.py`) are shared with the parser.
* `parser.py`: text as command lists (the other direction, Phase 5). Pure. `parse_text` reads the text of one data file into a list of `ParsedList` (owner, ID, name, page, records); `parse_commands` reads one list's lines. It accepts only what the printer could have written, plus the documented freedoms, and raises `ParseError` with the line and column otherwise; it never returns part of a file. It uses the same word tables as the printer (`forms`, `routes`, `shops`) and says every friendly line again to be sure the line is the one the printer would write. It does not know `printer.py`, and the printer does not know it.
* `checktext.py`: checking edited `.rpgsa` files (chooses the files, decodes them as UTF-8, calls the parser, words the result as `file:line:column: what to do`). Reads only; needs no project. The `check-text` command in `cli.py` calls it.
* `printout.py`: printing a project to the console or to a folder of `.rpgsa` files (chooses the files, checks that the folder is outside the data folder, writes). The `print` command in `cli.py` calls it.
* `shops.py`: Shop Processing and its item lines (605) as one block, like `routes.py`: the lines are rebuilt and used only if the rebuild is exact.
* `routes.py`: Set Movement Route and its display lines as text, both directions (`say_route`, `build`, `unsay_command`, `unsay_head`); it rebuilds the 505 lines and the printer uses a route only if the rebuild is exact.
* `forms.py`: the friendly words for single commands, `say` and `unsay` (the same table both ways; `say` returns a line only if `unsay` reads it back to the same parameters). So far Control Switches, Control Variables, Show Text, Show Choices, Show Scrolling Text, Comment and Script (the word; the lines are text lines), Loop, Break Loop, Label, Jump to Label, Common Event, Wait, sounds, pictures, Plugin Command, screen effects, animations, Transfer Player, changes of gold, items, names and switches, Battle Processing and more condition kinds (declared as field lists, one declaration for both directions) and the switch, variable and script kinds of Conditional Branch (its opener line; the block words stay the printer's). `textjson.py`: JSON on one line for the text.
* `cli.py` and `__main__.py`: the command line (`scan`, `plan` read only; `apply` and `undo` write through `apply.py`). Thin.

* `explore.py`: the explorer's model. `build_tree` (files → events/common events/troops → pages, with counts) and `list_nodes` (the commands of one list as `Node`s with `records` and `lines` ranges: the source map, computed from `blocks.lift`, `blocks.record_count` and `printer.node_lines`, so it cannot disagree with the text), `inspect` (properties, copies of the original records, the text lines), `select`, `render_tree`. Pure; the `explore` command and the window are thin views of it. A block whose pieces do not add up to its real records and lines is shown as one command, never with a wrong map.
* `editorwords.py`: the words of the text for editors, read from the private tables of `forms`, `routes` and `shops` (so they cannot drift). `scripts/make_editor_support.py` writes `editors/` from it (VS Code TextMate grammar, language configuration, Vim syntax, ftdetect, ftplugin, indent); `--check` is run by `tests/test_editor_support.py`. Pure; no editor is needed to run the tests.
* `textplan.py`: planning edited text against a project (`make_text_plan`): parse, base check, match by file, event ID and page, changed lists, dry-run patch, preview, warnings. Reads only. `report.py` words it (`render_text_plan`); the `plan-text` command in `cli.py` calls it.

* `textverify.py`: the check after `apply-text` has written (gate R4): the files in the data folder are the same set and only the planned ones changed (by checksum); each changed list equals the text's; each changed file prints and reads back; no new read problem. Reads only; raises `CheckFailed`, and `apply.py` then restores everything from the backup.

The manifest (`manifest.json` of an operation) is versioned: schema 1 = renumbering; schema 2 adds the `kind` field (`renumber` or `text`) and text operations, which need a reader of version 2 (`min_reader_version`). Renumbering operations still say 1, so an older tool can undo them; an older tool refuses a text operation with "update the tool". Text operations record `lists` and `lists_per_file`, never the path of a text file.

### Changing a number in a file

```
plan: [IntPatch(path, old, new), ...]
   │   path = where the number sits, e.g. ("events", 1, "pages", 0, "list", 3, "parameters", 0)
   ▼
span.parse_with_spans(bytes)  ->  value + byte range of every scalar
   ▼
patch.patch_ints(bytes, patches)
   │   refuses: a path that is missing or not a whole number, an old value that no longer matches
   │   (the file changed since the scan), two patches for one path, numbers the game cannot read exactly
   │   replaces only the bytes of those numbers
   │   re-parses the result and proves that nothing else changed (values, types, key order, list lengths)
   ▼
jsonio.write_atomic(path, bytes)
```

Only whole numbers (JSON integers) are patched. A string that looks like a number, a float, a boolean or a script is never changed by this layer.

## How to add a command to the table

1. Find its parameter shape in MZ's own definition (see [Tests](testing.md)), not in memory or in an example.
2. Register it in `commands/table.py` with a function that returns the roles of the slots that hold a switch or variable ID, a script or text. If the roles depend on other parameters, say which in a comment.
3. Add one case per shape to `SPEC` in `tests/test_command_table.py`, with the parameters copied from the definition. A registered code without a case fails the tests.
4. If the command is a known gap, remove it from `KNOWN_GAPS` in the same change.
5. Add a scan test for each role when the scanner exists.

## The window (`rpg_story_window/`)

A separate package, so the core stays standard-library only and a machine without PySide6 loses nothing. Dependencies point one way: the window imports `rpg_story_adjuster`; the core never imports the window.

* `viewmodel/` (a package; pure, no Qt). It is split by what each part is about, and `viewmodel/__init__.py` only gathers the names, so the window and the tests still say `viewmodel.load`, `viewmodel.preview_change` and so on: `tree.py` (the tree, `Loaded`, `load`, the rows of maps without events, `details`, `title_of`), `usage.py` (where a switch or variable is used, and `locate` / `locate_place` from a use to its row), `change.py` (a new number: preview and apply), `texts.py` (editing text: one page, several files, find and replace), `backups.py` (the list of backups and Undo) and `outcome.py` (`Outcome` and the words for a list of files, which the others share). Each part imports only from `outcome` and, where it must, `tree`; none imports the package itself. The rest of this entry says what the parts do, under the old single name, `viewmodel`. `viewmodel.tree` (pure, no Qt): `load` (project → tree, files and problems, using the same loaders as the command line), `children` (the skeleton, or the commands of a page when it is opened), `details`, `list_view` (the records of a list as one JSON line each, the printed text, and the ranges to mark) and `title_of`. It calls the public `explore.list_of` and `explore.entries`.
* `choices` and `parse_pick` (the picker's names from `project.system_names`, and the number a picker text stands for), `find_uses` (the `scan` answer as one row per use, with its words from `report.describe_*`) and `locate` (where a use sits in the tree, as child positions to follow; the same positions work after the lazy page is filled).
* `preview_change`, `apply_enabled`, `apply_change`, `last_change`, `undo_last` (reassign as plain results: a `Preview` with the plan's own text and flags, an `Outcome` with sentences; they call `make_plan`, `apply_plan` and `undo_operation` and never raise for a refusal).
* `viewmodel.text_to_edit` chooses the text for the selected row: the page's (`page_text`), all pages of an event (`print_file(..., event)`), or a whole file (`print_file`), as a `PageText` with its `scope`. All three go through the same `preview_text_change` / `apply_text_change`; the core was already made for several lists and files in one text plan.
* `find_bar.py` (needs PySide6): the find box under the text of `TextEditDialog` and of every tab of `MultiTextDialog` (one bar that follows the tab that is showing, `set_edit`). The matching is pure, in `textsearch.occurrences` and `textsearch.step` (next, previous, wrapping, "stay" while typing); the bar only turns characters into Qt's UTF-16 offsets (`editorstyle.utf16_map`) and selects.
* `files_dialog.py` and `multi_text_dialog.py` (need PySide6): the picker of files and the tabs (one `CodeEdit` per file, one `ViewController` bar for all, `add_edit`); they hold texts and hand them back. `viewmodel.files_with_text`, `texts_of_files` and `preview_texts_change` give the core one plan for all the files (`make_text_plan` already takes several), so there is one Apply, one backup and one Undo. `MainWindow.edit_several_files` is the flow, like `edit_text`.
* `search_dialog.py` (needs PySide6): the find-and-replace dialog. It lists what `textsearch.find` gives it (through `viewmodel.search_texts`), keeps a tick per place and hands back a `viewmodel.SearchRequest` (word, replacement, options, the keys of the unticked places); "Show in the tree" closes it with `place` (a `textsearch.Match`, which carries its event and page numbers) and `state` (the search as it stands), and `viewmodel.locate_place` gives the tree route of that place. `MainWindow.find_and_replace` prints every file once for each reading of the project (`viewmodel.printed_texts`, kept in `_printed`; the last search is kept in `_last_search`, and both are dropped by `open_project`), turns the request into new texts (`viewmodel.replaced_texts`) and goes through `preview_texts_change`, the preview dialog and `apply_text_change` like several-files editing, so there is one backup and one Undo. A refused preview returns to the dialog with the same request. For the person's own editor `external_editor.MultiSession` keeps one scratch folder with a scratch file per tab (`poll()` gives `({file: text}, problem)`), and `command(editor, *paths)` starts the program with all of them.
* `backups_dialog.py` (needs PySide6): the list of every change in the backups. It shows the rows of `viewmodel.backup_rows` (`BackupRow`: when, what, state, files, a detail sentence, `can_put_back` from `apply.undo_blocker`, a read-only look ahead) and returns the row chosen; the window asks, then puts it back with `viewmodel.undo_last(path, operation)` (the same `apply.undo_operation`, with all its checks).
* `name_list_dialog.py` (needs PySide6): a small window with a list of names, a box to narrow it and a button to copy what is shown. The backups dialog opens it for the files of a long change (`viewmodel.short_files` writes the short form used in sentences: the first three names and the count of the rest).
* Keeping the place: every tree row carries its address (`viewmodel.place_key` of each row down from the file: kind, file, number, where its records start; not the title), `MainWindow._place` records which rows are open and which is selected, and `open_project(..., keep_place=True)` (after Apply, Undo and put-back) opens them again with `_restore_place`; a row that is gone falls back to the deepest row that exists.
* `change_dialog.py` (needs PySide6): the preview dialog; the Apply button follows `viewmodel.apply_enabled`. It shows number previews and text previews alike (`Preview` and `TextPreview` have the same fields it reads).
* `text_dialog.py` (needs PySide6): the editor for one page's text. It only holds and returns the text; `viewmodel.page_text` makes it (from what the window has read, with `printer.print_file` and its base line), `viewmodel.preview_text_change` checks it (it writes the text to a temporary file outside the project and calls `textplan.make_text_plan`, so the window and `plan-text` cannot disagree) and `viewmodel.apply_text_change` applies it with `apply.apply_text_plan` (same backup, check and rollback as `apply-text`; Undo is the same Undo).
* `editorstyle.py` (pure, no Qt) and `code_edit.py` (needs PySide6): colours and indentation of the page text. `editorstyle.classify(line)` gives the coloured parts of one line from `editorwords.vocabulary()` (the table the VS Code and Vim files are generated from, so all of them colour the same words), `enter`, `closer_indent`, `next_indent`, `tab_stop` and `dedent_amount` are the indentation rules, `LIGHT` and `DARK` the colour tables. `code_edit.py` has the `QSyntaxHighlighter` (one line at a time), `CodeEdit` (Enter, Tab, Shift+Tab; read-only editors are left alone) and `apply_theme`. The choice (`auto`, `light`, `dark`) is kept in `settings.py` under `editor_theme`.
* `viewsettings.py` (no Qt; the value and its checks are pure, `load` and `remember` read and write the settings file) and `view_bar.py` (Qt): how text is shown. `viewsettings.View` is one immutable value (theme, font family, font size, wrap, line numbers) that checks every value it is given (a bad one keeps the old one), `load()` reads it from the settings file and `remember(before, after)` writes only the keys that differ, so the other keys of the file (the editor program, unknown ones) stay. The window owns the one `View` (`MainWindow.set_view`), the panes, the dialogs and the View menu follow it; a dialog's `ViewController` joins its text, its `ViewBar` (the row of controls) and `set_view`. `editorstyle.classify_preview` colours a line of a text preview (`+`, `-`, the heading of each changed list, warnings, and the command words as in the editor); `CodeEdit` gives the preview a full-width tint for each added or removed line (`DIFF_TINT`), draws the line numbers (`_Gutter`) and, for a removed line followed by a similar added line, a stronger tint on the characters that differ (`editorstyle.word_marks`, pure), and reports Ctrl+wheel and Ctrl+plus/minus/0 as `zoom_requested`.
* `external_editor.py` and `settings.py` (pure, no Qt): the hand-over to the person's own editor. `external_editor.Session` writes the page text to a scratch `.rpgsa` file in its own temporary folder (refused when the temporary folder is inside the game), `poll()` looks at the file's modification time and size every half second and returns text only when it is new (an atomic-rename save is seen the same way as an in-place one), `read_text` accepts UTF-8 with or without BOM and any line ends. The program is started from an argument list, never through a shell. `settings.py` keeps the chosen program in a small JSON file in the user's settings folder (`RPGSA_CONFIG` overrides the folder in tests); a missing or damaged file means no settings. Nothing here writes to a game project.
* `progress_dialog.py` (needs PySide6): `run_with_progress(parent, title, work)` runs `work(progress)` in a worker thread (`QThread`) and gives back its result or raises its error on the screen thread; a dialog names the step and the file (after 0.4 s) and the window's panes and menus are switched off meanwhile. `viewmodel.describe_progress` makes the words. The core only calls a `progress(text, done, total)` callback (`apply_plan`, `undo_operation`, `read_snapshot`, `read_parts`; `viewmodel.load`, `preview_change`, `apply_change`, `undo_last` pass it on); the callback never changes a result.
* `window.py` (needs PySide6): shows what `viewmodel` returns. It decides how things look and nothing else. It never writes to a project; when it does, that goes through `apply` like everything else.
* `__main__.py`: `python -m rpg_story_window [PROJECT]`; explains how to install PySide6 when it is missing.
* `smoke_test_qt.py`: drives the real window, by hand (see [Tests](testing.md)).
