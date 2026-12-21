# Tests

## Running the tests

```
python -m unittest discover -s tests   # unit tests, standard library only
node --test "scripts/*.test.mjs"       # tests of the docs check and the version script
node scripts/check-docs.mjs            # links, heading links and the docs index
node scripts/version.mjs check         # every version file says the same
```

## The window

`tests/test_viewmodel.py` tests the pure part of the window. `tests/test_window_logic.py` runs `window.py` against a stand-in for PySide6, which catches wrong names, arguments and the lazy tree, but cannot tell whether real Qt draws anything. CI does not install PySide6. The real window is tested by hand, on Windows:

```
pip install PySide6
python -m rpg_story_window.smoke_test_qt
python -m rpg_story_window.smoke_test_qt --project "D:\Games\MyGame\data"   # read-only timings on your own project
```

It prints PASS or FAIL per step (one of them runs the progress runner with a real thread and checks that a quick job shows no dialog and a slow one does; another reads the map names of a `MapInfos.json` (the rows, finding a map by its name or by the map above it, the picker); another opens the page-text editor, closes it with and without changes, and edits a page, applies and undoes it through the window); another types a small block into the editor with real key events (Enter, Tab, Shift+Tab, colours, dark); another checks the diff tints and the marked words, line numbers, wrapping, font and zoom keys of the text widget; another builds the picker and the tabs of several files; another drives the find box of the editors (Next, Previous, wrapping, the options, an emoji before a place, the bar following the tab that is showing); another runs find and replace through the window (the list, ticks, narrowing, one preview, one Apply, one Undo, the speaker left alone, "Show in the tree" and the search coming back); another builds the list of backups (and the small window with every file of a long change) from rows and checks the details and that the button follows the row; another hands a page to a fake "own editor" and checks the scratch file, the read-only editor, the text coming back and the folder removed; `--show` makes the window visible.

## What the tests cover

The tests mirror the package. Pure rules (the table, the scanner, the printer, the parser, the planner) get the most tests because they are fast and need no disk. The boundary is tested on small projects built in a temporary folder.

## Golden files

`tests/golden/corpus/*.rpgsa` is the printed text of the corpus. A change to the printer shows as a diff there. To accept a deliberate change: `UPDATE_GOLDEN=1 python -m unittest tests.test_printer` (in PowerShell: `$env:UPDATE_GOLDEN="1"; python -m unittest tests.test_printer; Remove-Item Env:UPDATE_GOLDEN`; in Command Prompt: `set UPDATE_GOLDEN=1 && python -m unittest tests.test_printer`), then read the diff of `tests/golden` before committing it. The same tests print every list of the corpus and read it back with the parser (`tests/test_parser.py` is gate R3 and the table of bad inputs; it also checks that the printer and the parser agree on which characters a text line may hold). `tests/golden/families.rpgsa` is one list with every kind of command the printer has words for (built by `tests/families.py` from the tables of `tests/test_forms.py` and `tests/test_routes.py`): a readable sample of the whole syntax, and a file to try editor support on.

## Fixtures must have the real shape

A test that passes against a shape the code invented proves nothing. Fixtures use the parameter shapes MZ itself defines, copied from:

* the engine's command definitions, for example the typed list in [`rmmz-types` `commands.d.ts`](https://cdn.jsdelivr.net/npm/rmmz-types@1.5.0-3/lib/data/commands.d.ts), and the behaviour of `Game_Interpreter` in `rmmz_objects.js`; and
* real data from a project the author owns, kept as a small anonymised fixture, when one is available.

`tests/corpus.py` is the hand-made corpus (a small project with every block shape the rules describe and eight lists that must stay raw; nothing cut from a real game) and `tests/test_check.py` runs the round-trip gates on it, proves each gate can fail, and tests the `check` command. `tests/test_lint.py` tests each lint rule on a small invented project in the real MZ parameter shapes (what it must find, and what it must leave alone: an erase by a common event, a sequence that advances by itself, an empty autorun page), and `tests/test_cli.py` the `lint` command. `tests/test_command_table_real.py` holds commands copied from ten maps of a real game (parameters only, no dialogue or map data), and checks that every command code seen there is registered, a known gap, or known to hold no ID.

The table has a **spec test**: for every registered code, the roles the table returns for each shape MZ defines are listed in the test, written from the definition. Changing the table without changing the spec fails the test, and changing both needs a reason in [the decision log](decisions.md).

## What CI does

`.github/workflows/ci.yml` runs on every push to `main` and every pull request: the docs and version scripts on Linux, and the unit tests on **Windows**, the platform users have (a path or encoding bug shows there first). It does not run a GUI; the core has none.

## Writing a test

* A new pure rule gets a test in the matching file.
* A bug fix starts with a test that fails for the bug.
* Name the encoding in every `read_text` and `write_text` (`encoding="utf-8"`).
* Compare paths with forward slashes; never assume the machine's separator.
