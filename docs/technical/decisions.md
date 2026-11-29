# Decision log

One short paragraph per decision, newest last: what was decided, why, and what was left out. Future you forgets the why.

## Sibling of the asset tool, not part of it (2026-11)

Decided: event logic lives here; assets, names, references and audio stay in [rpg-asset-tools](https://github.com/volpison/rpg-asset-tools). Changing a switch or variable ID everywhere was first planned inside the asset tool and moved here on 2026-11-27.
Why: it is game-logic editing with different risks, and it needs its own table of event commands, which also serves the printer and the parser.
Left out: a shared library. The two projects each keep their own knowledge of the commands until a third project needs it.

## Docs live in the repository, every change is a pull request (2026-11)

Decided: documentation is Markdown under `docs/` with a short README; nothing is pushed to `main`; each change is a pull request with one topic and a "Check before merging" list; pure moves and behaviour changes are separate. These are the house rules from [the conventions](../../CONVENTIONS.md).
Why: small, checked changes are easy to review and undo, and CI judges them before they land.
Left out: direct pushes, even for tiny fixes.

## The core is standard-library Python, command line first (2026-11-29)

Decided: Python 3.10 or newer, no dependencies in the core, tests with `unittest`, a command line first and no GUI in the core. CI runs the tests on Windows.
Why: the same habits as the asset tool, nothing to install for the core, and users are on Windows. A window can come later, on top of the same functions.
Left out: pytest and a `pyproject.toml` for now; they come back when a command-line entry point or a dependency needs them.

## The command table is checked against the engine's definition (2026-11-29)

Decided: the table is written from MZ's own parameter definitions, a spec test lists the shapes MZ defines for every registered code, and fixtures use those shapes.
Why: an earlier attempt (the branch `deepseek/testsite`) had its table and its tests agree with each other and disagree with MZ. For Control Variables (122) the real shape is `[start, end, operation, operandType, operand…]` and for a variable test in Conditional Branch (111) it is `[1, variable, operandType, operand, comparison]`; the attempt had the operand type last in both. On real shapes its scanner reported variable 10 as used in `if Variable[5] >= 10` (a constant) and missed variable 7 in `if Variable[5] == Variable[7]` and in `Variable[5] = Variable[7]`; a reassign would have rewritten the constant and left the real IDs. The rescan that proves a reassign uses the same table, so it cannot catch such an error.
Left out: trusting examples written from memory, and any rule of the form "the tests pass, so the table is right".

## The first attempt is reference, not a base (2026-11-29)

Decided: the branch `deepseek/testsite` is not merged. Its span parser and surgical number writer (change only the bytes of the edited number, re-parse, check that nothing else changed, write atomically) are worth keeping and will be ported in their own pull request, with their tests, after review. Its table, scanner and apply are rebuilt on the corrected table.
Why: it came as one large change with a table that is wrong, a post-check that leaves files written when it fails (the roadmap says roll back), ranges that are skipped where the roadmap says refuse, and a window and a printer built before the scanner was right.
Left out: salvaging the whole branch.

## House skeleton first (2026-11-29)

Decided: before any feature, the repository gets the house structure: docs layout and index, conventions, CLAUDE.md, pull-request template, CI, version file and release workflow. A data-format page is added with the first file the tool saves (backups and undo, phase 4).
Why: features then land in the structure, and CI judges them from the first one.
Left out: a `file-format.md` page now. The tool saves nothing yet.

## The shape of the command table (2026-11-29)

Decided: for each command code the table has a function that returns only the slots that matter, as `Role(kind, index[, end_index])` with the kinds switch, variable, switch range, variable range, script and text. A slot that is not listed is never scanned or rewritten. A range is one role with its first and last index. A flag counts only when it is exactly the int the definition names (JSON `true` is not 1). An incomplete or odd shape yields no role for the part that cannot be placed, never an exception and never a guess. 34 codes are registered: every command that takes a switch or variable ID in MZ's definition (including by-variable designations and operands for gold, items, actors, enemies, pictures, locations and battles), plus the text and script commands.
Why: the roles depend on other parameters (the operand type, the designation flag), so a flat list of positions cannot express them, and listing only what matters keeps the rest safe by default. This keeps the idea of the first attempt (a function per code) with correct shapes.
Left out, and listed in `KNOWN_GAPS` so that it is visible and tested: Set Movement Route (205, 505), which can hold Switch ON and OFF route commands and scripts, and plugin commands (356, 357). The scanner must report these codes as "not covered" and not as "no hits". Also not here: page conditions, troop and enemy conditions and common-event triggers (they are not commands; phase 1 adds them).

## 2026-11-29: the command table was read against the engine's own source and a real project

What: every `Game_Interpreter` command that reads or writes a switch or variable in `rmmz_objects.js` (111, 121, 122, 125-128, 201-203, 231/232, 285, 301, 311-318, 326, 331, 332, 342, plus the shared helpers `operateValue`, `iterateActorEx` and `picturePoint`) was compared slot by slot with the table; all agree. Ten maps of a real game were scanned: 34 distinct command codes, all either registered, a known gap (205/505) or holding no ID. Real parameter lists are kept as `tests/test_command_table_real.py`.

Why: until now the table rested on type definitions and knowledge of the interpreter. Move routes in these maps use route codes 0, 1, 3, 11, 15-19, 29, 35-37, none of them Switch ON/OFF (27/28), so 205/505 stay a documented gap.

Left out: reading move routes (27/28 and script 45); that is a later change of its own.

## 2026-11-29: the span reader and the patcher were reviewed and rewritten, not copied

What: `span.py` and the surgical writer of the first attempt (`deepseek/testsite`) did the right thing (change the bytes of a number, re-parse, check) and were used as the starting point. The versions here differ where review found faults:

* The first reader returned the raw text of a string, so `"a\"b"` came back as `a\"b`, and it treated a string like `"123"` as a number span that the writer would happily patch. Here strings are decoded like `json.loads`, and every span says its kind; only a `"int"` span is patched.
* It accepted duplicate keys (one path, two values: the span of the last one silently won), control characters and bad escapes in strings, and had no limit on nesting. Here they are refused.
* The writer accepted two patches for one path (the second would land on shifted bytes) and any `new_value` (`True` would have been written as `True`). Here a duplicate path, a non-integer and a number beyond 2^53 - 1 (not exact for the game's JavaScript) are refused.
* It mixed the edit, the proof and the disk in one function, and its comment promised a rollback that did not exist (nothing is written before the proof, so none is needed). Here the edit and the proof are pure (`patch.py`), the disk is `jsonio.py`, and backup and rollback stay with `apply`.
* The proof also checks key order and the kind of every value (1, 1.0 and true are different), and the proof functions are tested on their own with wrong edits, because a proof that is only ever shown right edits proves little.
* The temporary file is created exclusively (a link left at a fixed name is never opened), flushed and synced before the replace, removed on failure, and the original's permissions are kept: if they cannot be copied, nothing is written rather than widening access.
* A patch to the value a number already has keeps its bytes (`-0` stays `-0`), and integers of thousands of digits are refused as a parse error, not a crash (found in review by CodeRabbit).

Why: the writer is the one place that changes a game, so it was held to a higher bar than the table.

Left out: patching strings, floats and booleans (reassign only changes IDs, which are whole numbers); a rollback and a backup (they belong to `apply`); reading very large files in pieces (MZ data files are a few megabytes at most).

