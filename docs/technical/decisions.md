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

## 2026-11-29: the roadmap was redesigned from four brainstorms and the real maps

What: the author asked four other AIs (DeepSeek, Gemini, Grok, ChatGPT) how a pipeline MZ JSON → AST → readable text → AST → MZ JSON could be built. Their notes were compared with each other, with the project's rules, and with measurements on ten real maps and the engine source. The result is [the pipeline page](pipeline.md) and a new [roadmap](../../ROADMAP.md) (phases 0 to 7).

**Taken, because all or most of them agreed and it fits the rules:** an intermediate representation shared by printer, parser and scanner; one command table as the source of truth; unknown commands kept as raw nodes and printed as one JSON line, never dropped (all four); proving the plumbing on raw data before pretty parts, with a corpus-based round-trip gate in CI (DeepSeek, Gemini); source locations on every node (Grok, ChatGPT); keeping the original records next to the interpreted structure (ChatGPT); a per-page "dirty" flag so only edited pages are rewritten, range splitting for reassign, and a post-write proof with checksums of untouched files (Gemini); a prefix for dialogue lines so text cannot collide with syntax (Gemini); the tests listed as contracts (Grok); a read-only explorer window first, with the core independent of the toolkit (ChatGPT); the printer deterministic and the parser refusing instead of guessing (Grok).

**Changed:**
* *Flat records and a tree, not one or the other.* Grok keeps the flat command list with its indent; DeepSeek and Gemini build a nested tree. The scanner needs no structure and must never infer, so it reads records; the printer and parser need structure, so they read blocks lifted from the records. Both are small and tested against each other (R2).
* *Block structure comes from the table as a function of the parameters.* Gemini's table has a fixed "is a block opener" flag per code. The real maps show that Battle Processing (301) opens a block only when Can Escape or Can Lose is set, so a fixed flag misreads indentation. This is the same kind of error as the first attempt's command table (decision of 2026-11-29 on the table).
* *Gemini's per-slot role list is not used.* Its entry for Control Variables marks the operand as raw, so a variable used as an operand would be missed, and the entry for Conditional Branch marks everything after the type as raw. The table's roles are a function of the parameters (see the table's decision).
* *Byte-identical by splicing, not by a second mode.* DeepSeek offers "semantic equivalence" (canonical JSON, whole files rewritten) as the default and byte-identical as an optional late phase. Here byte-identical is the rule from the start: an edited file changes only the bytes of edited numbers or of one page's list. The canonical comparison is used as a *test* (R2), never as a way of writing.
* *Order of phases.* Brainstorms start with the pipeline. The concrete request (where is it used, change the IDs) comes first (phases 1 and 2), because it is useful sooner and exercises the table and patcher on real projects before the text format exists.
* *The text is a view, not the source.* DeepSeek's recommended workflow (the text is canonical, the editor read-only) suits a game built from text. This tool serves people who keep using RPG Maker MZ, so the JSON stays the source and a page is edited in the text or in the editor between two applies (no three-way merge).

**Left out:** TypeScript (DeepSeek; the core is standard-library Python); effort estimates in weeks (not reliable, not kept); the `◆` glyph of the editor's display as syntax (Grok; hard to type and to search, plain ASCII chosen); a generic node with a dictionary of properties (ChatGPT's sketch; typed fields catch a wrong shape); a VS Code extension, a plugin schema mechanism and dialogue-to-events (kept as phase 7 ideas, not commitments).

**What the real maps showed** (ten maps of one real game, so a sample, not a proof for every project): the stored `indent` equals the depth derived from the block rules in all 161 command lists (835 commands), once Battle Processing's conditional block is handled; the compact JSON serialisation of each page's list equals the file's bytes in 161 of 161 pages, so replacing one list is safe; move routes are nested lists inside command 205's parameters. Common Events, Troops and plugin-heavy projects were not available and are named in the phase gates.

## 2026-11-29: records and the walker (phase 1, first part)

What: `Record(code, indent, parameters, index, path)` is a command as the file has it; the walker (pure, over parsed JSON) yields every command list with a label for people, and a list of problems. `project.py` is the boundary that finds and reads the event files (`Map###.json`, `CommonEvents.json`, `Troops.json`). Movement route lists are walked too, as a second kind of list.

Why these choices:
* *A place is a JSON path.* The same tuple the span reader and the patcher use, so a scan hit, a plan and a patch point at the same bytes by construction.
* *Route steps differ from commands, in the real maps.* A route step has no usable `indent` (`null`) and often no `parameters` entry at all (`{"code": 1, "indent": null}`), where an event command always has both. So `indent` and `parameters` may be `None` on a route record, and `Record.params` reads an absent entry as no parameters. For event commands a missing indent or parameters entry is a reported problem, not silently repaired.
* *Command 505 is not executed.* `rmmz_objects.js` has no handler for 505; the engine runs a route from command 205's own parameters (`params[1]`). The 505 lines in the list are the editor's display of the same steps. The walker treats 505 as an ordinary record and walks the route from the 205 record. Consequence for later: a route step that holds an ID (Switch ON/OFF) lives in two places, the 205's route and its 505 lines, and a change must keep both in step.
* *A skipped entry keeps its true position.* `Record.index` is the position in the file's list, so a skipped broken entry does not shift the numbers in a report.
* *Reading uses `json`, changing uses the strict reader.* A scan needs values and should still work on a file with a quirk; a plan re-reads through `span.parse_with_spans`, which refuses duplicate keys, so a plan on such a file fails before any write.
* *Problems are data, not exceptions.* One broken entry must not hide the rest of a project, and "not read" must be visible in the report.

Checked on the real project (not committed; it holds game text): the ten maps give 161 command lists with 835 commands (the same numbers as the earlier indent measurement) plus 180 route lists with 248 steps; the common events give 300 lists with 1,184 commands plus 13 route lists with 158 steps; the troops give 40 lists with 74 commands. No problem reported anywhere. The fixtures' shape for common events (`id`, `list`, `name`, `switchId`, `trigger`) and troops (`members`, `name`, `pages` with `conditions`, `list`, `span`) was confirmed against the real files after the tests were written from MZ's defaults.

The two measurements of the pipeline page also hold on them: across the 340 command lists of the common events and troops (1,258 commands) the stored `indent` equals the derived one with no exception, and all 353 lists, route lists included, re-serialise to the file's bytes. Combined with the maps: 501 command lists, 2,093 commands, no exception. Every command code in the common events and troops is in the table, a listed gap (205, 505), or holds no switch or variable (the engine's `Game_Interpreter` reads none in them); the real parameter lists that carry roles (for example Change HP with a *variable* operand, `[0, 2, 1, 1, 2, true]`) were added to `tests/test_command_table_real.py`.

Left out: page conditions, enemy action conditions and common event trigger switches (the scanner will read those; they are not command lists); interpreting any command.

## 2026-11-29: a picture of the roadmap, generated from the roadmap

What: `docs/roadmap.svg` shows the phases as cards on a timeline (done, current, later, and "n of m steps"). `scripts/make_roadmap_svg.py` draws it from `ROADMAP.md` alone: the one-line summary of each phase (the "in one picture" block) and the ticked and unticked checkboxes of each `## Phase N` section. A phase is done when every box is ticked; the first phase that is not done is the current one.

Why generated, not drawn: a hand-made picture is a second copy of the plan and drifts from it. Here the roadmap stays the only place the plan is written, ticking a box is the whole update, and a unit test (`tests/test_roadmap_svg.py`) fails when the committed picture differs from what the roadmap would produce. The test runs in the existing Windows job, so no new CI step is needed.

Left out: hand-placed go / no-go gates and "carried over" bands as in an earlier picture for another project (they would have to be written into the script, not read from the roadmap); estimates of size (the roadmap has none); a PNG (the SVG renders in GitHub and in the browser, and has a title and a description for screen readers).

## 2026-11-30: the scanner (phase 1, second part)

What: `scan(walk, "switch" | "variable", n)` returns hits (slots that hold exactly n), ranges (Control Switches / Variables ranges that contain n among other IDs) and coverage. `report.py` turns it into text and `python -m rpg_story_adjuster scan PROJECT --switch N` prints it. Read-only.

Decisions:
* *The table says what a command does with an ID.* `Role` gained `use`: `set`, `read` or `condition` (and `script` / `text`). The scanner knows nothing about commands; adding a command to the table is enough for it to be scanned. The spec cases for IDs are unchanged; a second list of cases covers the uses.
* *A range is a hit only when it is one ID.* Control Switches 10 to 10 is a hit (two slots to change). 10 to 15 contains 12 but is reported apart, because one number cannot move just 12. Splitting ranges is phase 5.
* *Coverage is part of every result.* A scan that says "no hits" must also say what it did not look at: commands that can hold an ID and are not read yet (the gaps), command codes the project does not know, problems the walker met, and the places not searched in this version (scripts reached by another name, plugin arguments, page conditions). The 505 lines are not listed on their own: they repeat the steps of a 205 and the engine ignores them.
* *Codes are classified, not guessed.* `coverage_of(code)` is `table`, `gap`, `no_id` or `unknown`. The `no_id` list (`NO_ID` in the table) is derived from the engine, not from memory: of the 113 command handlers in `Game_Interpreter` (`rmmz_objects.js`), exactly 26 touch a switch or variable (directly or through `operateValue`, `iterateActorEx`, `picturePoint`, `operateVariable`), all 26 are in the table; 3 are gaps (205, 356, 357); 5 are registered for text, script or input; the remaining 79 touch nothing and are the core of `NO_ID`, plus the end and continuation codes that have no handler of their own. A test keeps the arithmetic (26 + 79 + 3 + 5 = 113). This is the strongest check of the table so far: no command that the engine lets touch a switch or variable is missing from it.
* *Movement route steps are never read as event commands.* A route step's code is a different number space (0 to 45); the scan skips route lists and counts them as not searched.
* *The command line is thin and survives odd consoles.* Output is written with replacement for characters the console cannot show (names in other alphabets), and uses plain `x` rather than a multiplication sign.

Checked: on the real project, the scanner's counts equal an independent count written separately from the engine's rules, for switches 1 to 59 and variables 1 to 59 (118 numbers, 176 hits and ranges, no difference). The oracle covers the commands that occur in that project; commands that do not occur in it are covered by the unit tests only.

Left out (next, in this phase): page conditions, enemy action conditions, common event trigger switches, movement routes.

## 2026-11-30: scripts and text codes in the scanner

What: `strings.py` (pure) finds references in a string; `scan.py` applies it to script text and message text. Hits go in `ScanResult.scripts`, `.texts` and `.dynamic`, apart from the slot hits.

Decisions:
* *Recognise a few spellings exactly.* `$gameSwitches` / `$gameVariables` with `.value(N)`, `.setValue(N, ...)` and `._data[N]`, N a plain whole number. `$gameSelfSwitches` is not a switch. Anything else (a saved copy of the object, a plugin helper) is not recognised, and every report says so.
* *Computed numbers are dynamic.* `value(x)`, `value(10 + 1)` and a cut-off call are reported apart, with no number, for their kind. They are never hits: they may or may not be the ID, and a tool that guessed would be wrong in one direction or the other.
* *A script is one text.* A Script command and its continuation lines (655) are joined with newlines, so a call split over lines is found; the hit is reported on the line that holds the number.
* *Context is a label, not a filter.* A reference inside a comment or a string is still listed, marked as such. The small scanner for comments and strings does not know regular-expression literals; a mistake there can change a label, never hide a reference.
* *Text codes: variables only.* `\V[n]`, either case; a backslash starts a code only when the run of backslashes before it has odd length; `\V[\V[3]]` is dynamic outside and a reference to 3 inside. The earlier docs claimed `\S[n]` for switches. That was wrong: core MZ has no switch text code, and the claim was removed. `\n[2]` (actor name) and `\c[6]` (colour) are not variables.
* *Listed, not edited.* These hits have no edit plan yet; changing a number inside a string needs the text patcher of phase 5.

Checked against the engine: `Window_Base.convertEscapeCharacters` in `rmmz_windows.js` turns every backslash into an escape character, turns each *pair* of them back into one literal backslash, and only then replaces `ESC V [digits ]` (case-insensitive) with the variable's value. So the odd-run rule is exact: three backslashes before `V[10]` are a literal backslash and a code; four are two literal backslashes. The replacement runs twice, so `\V[\V[3]]` resolves (outer dynamic, inner 3); a third level of nesting would not. The only text codes are V, N, P, G, C, I, PX, PY, FS and the symbols `{ } $ . | ^ ! > < \`; there is no switch code.

Not covered: the same codes are also used in database text (item and skill descriptions, system messages), which this version does not read. Template literals: the text of a template is a string and its `${...}` is code. A decimal number too long for Python's `int` is treated as dynamic instead of stopping the scan.

## 2026-11-30: conditions and triggers in the scanner

What: the walker also collects `Slot`s, IDs that sit outside any command list, and `scan` reports the ones that match as `ScanResult.conditions`. They are read from the engine's own checks in `rmmz_objects.js`:

* event page: `Game_Event.meetsConditions` reads `switch1Id`, `switch2Id` and `variableId` (the variable must be at least `variableValue`, which is a constant, not an ID), each only when its `...Valid` flag is true. `actorId` and `itemId` are not switches or variables; the self switch is a letter.
* troop page: `Game_Troop.meetsConditions` reads `switchId` when `switchValid`.
* common event: `autorunCommonEvents` (trigger 1) and `Game_CommonEvent.isActive` (trigger 2) read `switchId`. With trigger 0 the stored `switchId` (usually 1) is never read.
* enemy action: `Game_Enemy.meetsCondition` reads `conditionParam1` as a switch when `conditionType` is 6.

Decisions:
* *Only what the engine reads.* A condition whose flag is off keeps a leftover ID (1 by default). Listing those would put hundreds of false hits on switch 1. They are skipped, and the user guide says so.
* *`Enemies.json` joins the files read.* It holds no commands; it is read only for the action switch. The other database files are still not read.
* *The slot points at the number.* `Slot.path` ends at the ID, so phase 2 can patch it with the same `IntPatch` as a command slot.
* *Reported apart from command hits.* Different place, different wording ("a condition or trigger"), same rule: never edited by this version.

Checked: on the real project the valid switch conditions (page conditions of ten maps and the troop and common event files) are 10 in an independent count and 10 in the scan (switches 19, 25, 26, 27). The real project has no variable page conditions, no enemy switch actions and no common event with a trigger switch, so those paths are covered by the unit tests, whose fixtures follow the engine code above.

## 2026-11-30: movement routes in the scanner (end of phase 1 reading)

What: the scanner reads the steps of every movement route the walker found: the route inside each Set Movement Route command (205) and each event page's own `moveRoute`. `ROUTE_STEPS` in the table names the three steps that hold something: Switch ON (27) and Switch OFF (28) with a switch ID in `parameters[0]`, and Script (45) with text in `parameters[0]`. These come from `Game_Character.processMoveCommand` in `rmmz_objects.js`; the other steps of 0 to 45 read no ID.

Decisions:
* *A separate code space.* A step code of 27 is not command 27. The route table is its own small table, and a step whose code is outside 0 to 45 is counted as an unknown step in the coverage, like an unknown command code.
* *205 and 505 leave the gaps.* 205 holds no ID itself; its route is read through the walker. 505 is the editor's copy of the steps, which the engine ignores, so reading it would count every step twice. Both are now `NO_ID`. The gaps are down to the two plugin command codes (356, 357).
* *Route hits are ordinary hits.* A `Hit` has `step=True` and its `path` ends at the switch number, so phase 2 can patch it like any command slot. The report says "step N".
* *Route scripts go through the same string reader,* one step at a time (a route step is not split over lines).

Checked: on the real project there are 193 routes (one end step each: 193 steps of code 0, counted independently), all step codes are within 0 to 45 and the project has no Switch ON, Switch OFF or Script step, so the scan finds nothing new there and says so. The step paths are covered by unit tests only, from the engine code above.

## 2026-11-30: phase 2, the plan (first of two pull requests)

What: `plan.make_plan(walk, pairs, limits, signatures)` turns the scans of the old and the new numbers into a `Plan`: the `Change`s, the uses it `Left` alone, the conflicts, the warnings and the file signatures. `plan` on the command line prints it. Nothing writes.

Decided with the author (before the code):
* *Unedited uses need confirmation.* When the old number is also in a range, a script or a message (which this version cannot edit), apply will refuse unless the person confirms; the plan says so. Computed numbers (`value(x)`) are a warning only.
* *Backups go inside the project's data folder* (a `.story-adjuster/backups/<date-time>/` folder with only the changed files), so a backup travels with the game copy. Apply and undo are the second pull request.
* *Two pull requests:* the plan first (read-only, testable on a real game), then apply, backup, rollback, undo and the rescan proof.

Decisions in the plan:
* *Pairs are checked as a whole* (no number twice as old or new, none to itself, whole numbers from 1) before any scan.
* *A new number must exist.* `Game_Switches.setValue` and `Game_Variables.setValue` ignore an ID at or above the length of `$dataSystem.switches` / `variables`. A plan to a number above the last would silently do nothing, so it is refused when `System.json` says how many there are (and not checked when it does not).
* *A new number must be free.* Any use blocks it. A number the same plan moves away is free for the uses the plan edits, so swaps and chains work; a range, script or message that names it is not edited and would silently change meaning, so it still blocks. A range that contains a new number blocks it for the same reason.
* *All changes come from the original scan.* Each path is changed once, from its old value, so a swap needs no ordering.
* *A change is a path to one whole number,* the same kind of path `IntPatch` takes. A Control Switches range of one has two numbers (both change).
* *Signatures* (sha256 of the bytes that were parsed, for every event file read and for `System.json`, whose limits the plan used) travel with the plan so apply can refuse to write when any of them changed after the scan. Each file is read once; hashing and parsing use the same buffer.
* *The holes of the search stay visible.* The plan carries the scan's coverage. A file that could not be read, or a command or route step the project does not know, is printed in the plan and makes it need confirmation, like the uses it cannot edit. Plugin commands are not listed (every plugin game has them; the scan report names them).
* *The editor's copies of route steps change with the steps.* A Switch ON / OFF step in a Set Movement Route also exists as a 505 line. The engine ignores the 505 lines, but the editor shows them, so the plan also emits their paths (this keeps the rule recorded above: both places change together). They are not scan hits, so scan counts do not change. A 505 line that is not the copy of its step is left alone and warned about. A page's own movement has no 505 lines.
* *Numbers above the patcher's maximum are refused* even when `System.json` does not say how many switches there are, so every plan is one `IntPatch` can write.
* *Command line numbers are ASCII digits only,* and a number with thousands of digits is a command mistake (exit 2), not a traceback.

Checked: on the real project, for 238 numbers (switches and variables 1 to 119) the plan has exactly as many changes as the scan has slots, and all 272 planned paths point at an integer equal to the old number in the file's own JSON. The unit tests assert the same for every kind of place (command slots, route steps, conditions, common event triggers, enemy actions). Not yet checked: applying them (the second pull request).

## 2026-12-01: phase 2, apply and undo (second of two pull requests)

What: `apply.py` is the only module that writes to a game project. `apply_plan` and `undo_operation`, and the `apply` and `undo` commands.

The order of `apply_plan`, each step a promise (and a test):
1. refuse a plan that cannot be applied, has nothing to change, has no signatures, or needs confirmation that was not given;
2. signature check against the plan: every file it was built from (event files and `System.json`) must have the same sha256 as when it was read, and no new event file may have appeared; one difference stops everything before a byte is written;
3. patch every file in memory with `patch_ints` (which re-parses and proves that only the listed numbers differ); the bytes patched are the bytes that were checked;
4. backup of the original bytes of the files that will change, read back and compared, then the manifest, all before the first write;
5. write each file through `write_atomic`; any failure restores every file that was touched, including a half-written one;
6. rescan and compare with the plan: unnamed files keep their checksum, changed files have the expected checksum, no new read problem, each old number has lost its editable uses, each new number has exactly the uses that moved to it, and the uses the plan could not edit are unchanged. A difference restores everything and raises, loudly;
7. the manifest says `applied`.

Decisions:
* *The check after writing rolls back.* The roadmap said "fail loudly"; putting the files back as well leaves the project as it was, with the reason, and the backup stays for inspection.
* *Backup inside the data folder,* as the author chose: `.story-adjuster/backups/<date-time>-<code>/`. Known risk, written in the user guide: a deployment of the game may copy it, so the guide says to delete the folder before releasing. Verified by the author on 2026-12-01: the RPG Maker MZ editor ignores `data/.story-adjuster` (the game was opened and a map edited and saved with the folder present). Not verified against MZ's deployment.
* *The manifest is a versioned data format* (CONVENTIONS section 3): `file_type`, `schema_version` 1, `min_reader_version` 1. A newer or foreign manifest is refused with a plain message; unknown fields are kept when the manifest is updated. Status: `applying` (written before the first write, so a crashed run can be undone), `applied`, `rolled-back`, `undone`.
* *Undo only restores what the operation left.* A file whose checksum is neither "after" (what the operation wrote) nor "before" (an interrupted run already restored it) was changed since; undo refuses and changes nothing, because restoring would erase that work. The backup copy is checked against its recorded checksum before use. Undo takes the latest applied operation, or `--operation`.
* *Confirmation is a flag, `--confirm`,* for the two cases the author chose: uses the plan cannot edit, and an incomplete search.
* *The editor must be closed.* The editor keeps the project in memory and would overwrite the change on its next save. The tool cannot see that, so the user guide says it first; the signature check only catches a save that already happened.
* *Injectable writer.* `apply_plan` and `undo_operation` take the writer as an argument so the failure paths (disk full, torn write, a sneaky change) are tested without touching the real disk.

Checked: on a copy of the real sample, `apply --switch 25:150 --variable 8:151` changed 27 numbers in 4 files; the four files differ from the originals and the others are byte-identical; a rescan finds switch 25 gone and 150 holding the moved uses; `undo` restored every file byte for byte (compared by sha256 of the whole data folder). Failure paths are covered by tests: a changed file, a new file, a failing second write, a torn write, an unplanned change, a plan that misses a use, an unwritable backup location, a damaged backup, a changed file before undo, newer and foreign manifests.

Not verified: a run on Windows (file locking, the editor holding a file open), and MZ's deployment with the backup folder in `data`.

### Review follow-up on apply and undo (2026-12-01)

* *One lock for apply and undo.* `.story-adjuster/lock` is created with exclusive creation (`O_CREAT|O_EXCL`) and removed on exit; a second run is refused with a plain message. Without it two applies built from the same original bytes could discard each other's edits. A crash leaves the file behind; the message says to delete it. Not verified on Windows.
* *Re-check before every write.* Just before writing each file its checksum is compared with the plan's; a file saved by someone else in between rolls everything back.
* *A rollback that fails is not "rolled-back".* The status is `rollback-failed` with `failed_files`; undo accepts it (and `applying`) and restores the files named there.
* *Order by `sequence`,* a counter stored in the manifest, not by folder name (the random part of the name sorted wrongly within a second).
* *Manifest fields are validated* (non-empty `files`, plain file names without paths, known status); a damaged one is a refusal, not a traceback.
* *Files that could not be read are part of the inventory,* so confirming past them is not reported as a new file; their raw bytes are hashed before parsing so a later change is still caught.
* *The undo command printed by `apply` is quoted* for the shell in use, so paths with spaces can be pasted.
* *Rollback only touches files this run attempted.* A file rejected by the re-check (saved by the editor) was never written by us, so it is not restored over. The list is built after the check passes and before the write.
* *Failed-rollback recovery is bound to the contents left behind.* The manifest records `residual`, the checksum of each file after the failed rollback. Undo restores a file only if it still has that checksum (or the "after" one); a later edit, or an unreadable residual, is refused with a pointer to the backup folder.
* *Manual recovery names only the failed files,* in the message and the guide: the backup also holds files the run never wrote, whose backup copy can be older than what the user has now.
* *The lock's descriptor is closed when `os.fdopen` fails* (no file object owns it, and on Windows an open lock cannot be deleted). Found by the Windows CI run.

## 2026-12-01: phase 2 closed out

What: apply and undo (pull request 13) ran on the author's real game on Windows, with a good result, and the editor was opened afterwards. The editor ignores the backup folder inside `data`. That closes the exit criterion "the author's smoke test on a real copy"; the optional `System.json` label update stays open on purpose. Still not verified: MZ's deployment with the folder present (the guide says to delete it before releasing).

## 2026-12-01: phase 3, block rules and lift / lower (first of the phase's pull requests)

What: the block rules in the command table (`CONTINUATIONS`, `BlockRule`, `block_rule`) and `blocks.py` (`lift`, `lower`). No file is read or written here; the span reader's list ranges, `ListPatch`, the corpus and the `check` command are the next pull requests of the phase.

Decisions:
* *Block rules are a function of the parameters,* like the ID roles: Conditional Branch (with an optional Else), Loop, Show Choices (one "When" per choice, plus "When Cancel" when the cancel type is Branch, -2) and Battle Processing (a block only when Can Escape or Can Lose is true: If Win, then If Escape and If Lose as set). Show Text, Show Scrolling Text, Comment, Script, Plugin Command, Set Movement Route and Shop Processing carry continuation lines of the same indent.
* *Every body ends with a code 0 line.* Measured on the real sample: not only an empty branch has the empty line, every branch, choice answer and loop body ends with one, and so does the top of the list. This corrects the first reading of the pipeline page ("an empty body holds a code 0 line"). `lower` writes the line; the tree has no node for it.
* *Indent is derived,* except in `Raw`, which keeps the indent it had.
* *`lift` never guesses.* It lowers what it built and compares with the records; any difference, or any structure error, keeps the whole list as raw nodes. This is coarse (one odd command makes its whole list raw) and safe; the corpus check reports how many lists fall back, so the coarseness can be measured before it is made finer.
* *A code the table does not know is a `Raw` node,* also inside a good list. It is a plain command otherwise, so a plugin-heavy list still lifts.
* *Code 657 (the editor's copy of a plugin command's arguments) joins `NO_ID`,* like 505: the engine has no handler for it. Before this a search of a project with plugin commands called itself incomplete because of it.

Checked: on the real sample (maps, common events and troops: 501 command lists) every list lifts without falling back to raw and lowers to exactly the records; the blocks met there are Conditional Branch with and without Else, Battle Processing with If Win and If Escape, Show Choices with two choices and no cancel branch, and the continuation lines of Show Text, Comment, Script and Set Movement Route. Unit tests cover every rule, nested blocks, raw nodes and 12 kinds of broken lists.

Not verified against real data (not in the sample): Loop, "When Cancel" and "If Lose". They follow the engine's and editor's behaviour as written down here; the corpus check on other projects will say.

## 2026-12-01: phase 3, list ranges and `ListPatch` (second of the phase's pull requests)

What: `parse_with_spans(raw, containers)` also reports the byte range of every object and array when asked; `patch.py` gains `ListPatch(path, old, new)` and `patch_lists`. Nothing writes to a project: `patch_lists` is bytes in, bytes out, like `patch_ints`.

Decisions:
* *Containers are opt-in.* The existing callers get the same result and cost as before; a dict passed as `containers` is filled with `{...}` and `[...]` ranges (the opening bracket to one past the closing one).
* *A list is replaced by its compact serialisation* (no spaces, UTF-8 not escaped): the layout MZ writes, so the new bytes look like the old ones. Measured on the real sample: all 694 lists (command lists and movement route lists, in maps, common events and troops) equal that serialisation byte for byte, which is gate R1.
* *The patch is refused unless the file's list is the one the plan saw.* The comparison is by value and by kind all the way down, with key order (0 is not false, 1 is not 1.0), so a changed file is caught before any byte is produced.
* *A patch that changes nothing changes no byte,* even when the file's layout of that list is not compact. This is the exit criterion "a `ListPatch` that changes nothing leaves the bytes identical". When a list does change, the whole list gets the compact layout; a file with a different layout inside that one list gets a layout change there and nowhere else.
* *The proof is the one `patch_ints` has:* the result is parsed again, and every value outside the replaced lists is the same, with the same kind and the same key order. The shared check now compares a replaced value with `_same` (value and kind), which is the old integer check for integers.
* *Two patches that overlap are refused* (the same list twice, or a list inside another).
* *A list that cannot be written* (NaN, a value that is not JSON, a lone surrogate) is refused with the reason, not written.
* *Floats come back by value, not by text.* A list is rebuilt from values, so `1.50` inside an edited list becomes `1.5`. The proof is by value, as everywhere here; numbers outside the replaced lists keep their text. MZ's command lists hold floats rarely (picture and audio parameters are whole numbers).

Checked: on the real sample, for each of the 501 command lists, `ListPatch` with `lower(lift(list))` leaves the file's bytes identical, and with one more command at the top changes the file (and the proof passes). Unit tests cover shorter and longer lists, UTF-8, a stale old list, a path that is not a list, overlapping patches, bad new values, a byte order mark, and a proof that fails when the second reading differs.

Not done: nothing yet applies a `ListPatch` to a project; that comes with `apply-text`, with the same backup, signature check and rollback as `apply`.
* *A replacement nested beyond Python's recursion limit is a refusal* ("nested too deeply"), not a `RecursionError`; one nested past the reader's limit (64 levels) is refused by the proof as before. Found by CodeRabbit.

## 2026-12-02: keys beyond code, indent and parameters are kept (a fix to lift / lower)

What: a second real game (366 data files, 24,500 command lists, 875,984 commands) showed 831 commands with an extra key, `"collapsed": true`, which an editor plugin writes on folded blocks (Conditional Branch, Else, When [choice], Loop). `lift` built its check from the same three fields it kept, so it could not see the loss: an edit would have silently dropped the key. Found by comparing a patch of an unchanged list with the file, which was not byte-identical.

Decisions:
* *`Record` carries `extra` (the keys beyond the three, in file order) and `source` (the dict as the file has it).* Nodes keep `extra` for the records the tree is built from (a command, a block opener, a section); `lower` writes it after the three standard keys.
* *`lift` checks itself against the file's own dicts,* strictly (value, kind and key order, `same_json`), not against what it kept. Anything that does not come back, such as another key order, or extra keys on a continuation line or an end, keeps the whole list raw.
* *A raw node holds its dict (`source`) and lowers to it,* so a raw list is lossless whatever its shape was.
* *The gates compare with the file.* R2 is `lower(lift(list))` equal to the list as the file's JSON holds it, not to the walker's records: a record the walker skipped (a command without an indent, say) cannot hide behind a check made on the records. On both real samples no list is kept raw, none differs, and none has a skipped record.

## 2026-12-02: phase 3, the corpus and the `check` command

What: `check.py` runs the round-trip gates on a whole project, read-only; `python -m rpg_story_adjuster check PROJECT` prints them; `tests/corpus.py` is the committed corpus; `tests/test_check.py` runs the gates on it in CI.

Decisions:
* *The corpus is hand-made, not redacted from real games.* Real maps hold the game's text, and redacting them automatically can miss a string (names, script snippets, plugin arguments). Every shape the block rules describe is written out by hand, with invented text and explicit indents (never produced by `lower`, so the gates test the code against an independent description), plus eight lists that must be kept raw, each with a comment saying what is wrong with it. The real games stay a local check that runs before each pull request; they are not committed.
* *The gates are R1, R2 and R2b.* R1: the compact serialisation equals the bytes. R2: `lower(lift(list))` equals the list as the file holds it, strictly (against the file's own value, not the walker's records, so a skipped command shows). R2b: a `ListPatch` of each list by itself leaves the file's bytes identical (the roadmap's exit criterion). R3 and R4 keep their meaning in the pipeline table.
* *A gate that cannot fail proves nothing,* so `tests/test_check.py` breaks things on purpose: another layout (R1 only), a skipped command (R2), a `lower` that drops a key (R2, the bug of 2026-12-02), a patch that changes a byte (R2b), unreadable files (problems, not crashes).
* *Raw lists are reported, not failed.* A raw list is exact and refused for editing as blocks; how many there are is a number to read (the exit criteria say R1 and R2 hold on lists made only of raw nodes). The corpus test pins exactly which lists are raw.
* *The report says what the gates did not exercise* ("Not in this project: Loop, ..."), so "all gates pass" is not read as more than it is.
* *Exit status:* 0 all pass, 1 a gate failed or a file could not be read, 2 not a project.
* *Speed:* the strict reader is pure Python and runs twice per file (once for the gates, once inside `patch_lists`): about two minutes for the 72 MB second game. Left alone: it is a local check, and a faster reader is not worth a second code path that could disagree with the first.

Checked on two real games (local only): game 1 (12 files, 501 command lists): all pass. Game 2 (365 event files, 24,500 command lists, 875,984 commands, 26,915 routes): all pass, none kept raw, no unknown commands; in the report Loop (1,682), plugin command lines (7,517), folded blocks (831) and shop lines (196) were exercised; "When Cancel", Battle Processing and scrolling text did not occur there (the corpus covers them).

## 2026-12-02: phase 4, the syntax of the readable text (version 1)

What: [the syntax page](syntax.md) fixes the text of an event list, from the real lists of two games. No code changes.

Decided by the author (asked with examples, three questions):
* *Text lines are written between pipes* (`|text|`, the text being everything between the first and last pipe). Measured: 17% of the second game's Show Text lines end with a space and 11% contain a backslash code, so a JSON string per line (doubled backslashes) and a plain prefix (trailing spaces lost by an editor) were both worse. Left out: a JSON string per line; a pipe prefix with a visible end marker.
* *Blocks are closed with keywords* (`end if`, `end choices`, ...); indentation is cosmetic. Left out: indentation as structure; braces.
* *One text file per data file,* with headings for events and pages. Left out: a file per event; one file for the project.

Taken from the data and the rules, not asked:
* *A friendly form only when it reads back exactly,* otherwise `raw`. A list that does not lift is a `raw list` of records with their stored indent.
* *Extra keys (`"collapsed"`) are a JSON object after `@` at the end of the line.*
* *No names from `System.json`* and *no comments written by the printer,* so that the text depends only on the list.
* *Page conditions and the rest of a page are outside the text* in version 1; a text edit cannot touch them.
* *The version is in the first line;* a change to an existing form is a new version.

Not decided here (left to the printer pull requests, family by family): the words for the condition kinds other than switch, variable and script; the names of Game Data types; the other families after Common Event and Script.

## 2026-12-02: phase 4, the first printer (raw only)

What: `printer.py` prints a file as the text of the syntax page, with every command as a `raw` line, the block words, `|text|` lines and `raw list`. Golden files for the corpus; a throwaway reader in the tests (`tests/mini_reader.py`) rebuilds the records from the text and the tests prove they equal the file's.

Decided while building it:
* *A form is used only if the text says exactly what the records say.* `when N` only when the section's parameters are `[N, choices[N]]` in order; a section or closer with parameters, an absent `parameters` key, a stored indent that is not where the structure puts it, or a record with other keys than `code, indent, parameters` make the line or the whole list `raw`.
* *Records with non-standard keys in a `raw list` are one JSON object per line,* so nothing is reordered or invented (the syntax page says so).
* *Unsayable text is a `raw` line.* Line breaks, control characters, U+2028, U+2029, U+0085 and lone surrogates never go inside `|...|`; in JSON they are escapes.
* *A raw answer line still counts as an answer,* so a later `when 1` means the second one. The parser must do the same (found by a test of the throwaway reader).

Checked locally on real games (not committed): game 1 (501 lists) and game 2 (24,500 lists) print and read back exactly. The corpus does so in the tests.

Left for the next pull requests: the friendly families, one at a time; the `print` command; the parser (the throwaway reader is deleted when its R3 replaces it).

## 2026-12-03: the optional label update leaves Phase 2

What: the optional "update labels in `System.json`" item moved from the Phase 2 checklist to the ideas for later, so Phase 2 reads as complete. No code changes.

Why: the author judged it not important. A reassign moves the numbers in the event lists; the names the editor shows for the new numbers are the author's to rename, and a tool that renames them would write to a file `apply` otherwise never touches.

## 2026-12-03: the first friendly family, Control Switches and Variables

What: `forms.py` holds the words for single commands in both directions (`say`, `unsay`); the printer uses `say` and falls back to `raw`. Control Switches (121) and Control Variables (122) are the first family.

Decided while building it:
* *One table for both directions, and `say` proves itself.* A line is returned only if `unsay` reads it back to the same parameters (`same_json`: values and JSON types). The phase 5 parser will use `unsay`, so a word cannot be printed that the parser does not read. Left out: a printer with its own rules and a parser with another set, checked against each other only in tests.
* *Extras are read from the end of the command.* `unsay` returns what follows the command; a script operand is read with a JSON decoder, so a script containing ` @{` cannot be taken for extras. (The throwaway reader's first rule, splitting at the first ` @`, would have been wrong.)
* *The shapes that print friendly are the ones the table knows:* a range with start <= end, IDs >= 0, six operators, operand types 0 to 4 with their parameter counts, whole numbers only. Everything else stays `raw`.
* *Game Data keeps numbers* (`type=7 param1=2 param2=0`) until the types get words.

Checked locally on real games (not committed): all 86 of game 1's and 68,171 of game 2's Control Switches/Variables commands print in the friendly form; none stayed raw; print then read back gives the same records for every list.

## 2026-12-03: Conditional Branch, the switch, variable and script kinds

What: `forms.py` gets the opener line of a Conditional Branch (`if switch 71 is OFF`, `if variable 4 >= 10`, `if variable 4 == variable 6`, `if script "..."`). The block words (`else`, `end if`) were already the printer's; only the first line changed.

Decided while building it:
* *Only the three kinds the syntax page lists.* The other kinds (self switch, timer, actor, character, gold, item, button, and so on) stay a `raw` opener with the block keywords. In the real games they are rare except character (kind 6) and gold, item and button; they get words in later pull requests, one at a time.
* *The same rule as before:* a line is used only if `unsay` reads it back to the same parameters; unknown comparisons, negative IDs and non-whole numbers stay `raw`.

Checked locally on real games (not committed): game 1 prints 90 of 93 branches with words, game 2 49,661 of 52,085 (the rest are the other condition kinds); every list reads back exactly.

## 2026-12-03: Show Text and Show Choices

What: `forms.py` gets the opener lines of Show Text (101) and Show Choices (102), with the editor's words for position and background. Text lines and answers were already the printer's. A friendly opener may now have continuation lines (Show Text has its text lines).

Decided while building it:
* *A number without a word is written as the number* (`position=9`, `cancel=-3`, `default=-1`), as the syntax page promised, so plugin-made values still read back exactly.
* *`cancel=N`* is the choice that Cancel picks (0 and up); `branch` and `disallow` are the two special values (-2 and -1).
* *Names and faces are JSON strings* (`face="Actor1"`), so any character in them stays on one line; the reader of a line takes a string with a JSON decoder, so a name containing ` @{` is not mistaken for extras.
* *The older Show Text without a speaker stays `raw`* (four parameters), with its text lines.

Checked locally on real games (not committed): every Show Text and Show Choices of both games prints with words (game 1: 115 + 1, game 2: 73,536 + 6,709); every list reads back exactly.

## 2026-12-03: comments, scripts, scrolling text, loops, labels, common events and waits

What: `forms.py` gets the words for Show Scrolling Text (105), Loop (112), Break Loop (113), Common Event (117), Label (118), Jump to Label (119) and Wait (230); the printer writes Comment (108) and Script (355) as a word followed by text lines.

Decided while building it:
* *Comment and Script have no parameters in their opener.* The command's own first line is the first `|text|` line, so every line of a comment is a text line and an editor sees the whole comment as one block. This is the one place where a line of text belongs to the command above it and not to a continuation (the parser must read the first text line into the head's parameters, the others into the 408 or 655 lines). If any line cannot be a text line, or the parameters are not one string, the command stays `raw`, and its other lines keep the forms they have.
* *IDs and frame counts are whole numbers of 0 or more;* anything else stays `raw`.
* *Not in this pull request:* Plugin Command (357) and Exit Event Processing; they follow with the other families.

Checked locally on real games (not committed): in both games every one of these commands prints with words (game 2: 77,947 Common Event, 35,179 Wait, 24,677 Comment, 7,829 Jump, 4,769 Label, 3,293 Script, 1,682 Loop, 2,718 Break); every list reads back exactly.

## 2026-12-03: sounds, pictures and Plugin Command

What: words for Play BGM, BGS, ME and SE (241, 245, 249, 250), Fade Out BGM and BGS (242, 246), Save and Replay BGM (243, 244), Stop SE (251), Show, Move and Erase Picture (231, 232, 235) and Plugin Command (357).

Decided while building it:
* *A form can now be declared as a list of fields* (`forms._form`): kinds `uint`, `int`, `str`, `bool`, `obj`, `audio`, a table of words, or a constant `zero`. The declaration gives `say` and `unsay` together, so they cannot drift apart; the old hand-written forms stay as they are.
* *Words for pictures are the editor's:* origin `upper_left|center`, designation `direct|variables`, blend `normal|additive|multiply|screen`, easing `constant_speed|slow_start|slow_end|slow_start_and_end`. A number with no word is written as the number.
* *Move Picture is the MZ shape only* (13 parameters, the second one 0). Left out: guessing the older shape's missing easing.
* *A sound is one object with exactly four keys in order;* anything else is `raw`.
* *Plugin Command (357) is one line with the arguments as compact JSON;* the editor's display lines (657) follow as text lines, as before. Left out: reading the plugin's own declaration to name the arguments.

Checked locally on real games (not committed): all of these commands print with words in both games (game 2: 33,571 Play SE, 32,666 Show Picture, 10,323 Erase Picture, 9,398 Plugin Command, 4,267 Move Picture); every list reads back exactly.

## 2026-12-03: screen effects, animations, Transfer Player and the other condition kinds that occur

What: words for Fade Out and In Screen (221, 222), Tint and Flash Screen (223, 224), Shake Screen (225), Show Animation (212), Show Balloon Icon (213), Erase Event (214), Exit Event Processing (115) and Transfer Player (201); and for the condition kinds self switch, character facing, gold, item and button of Conditional Branch.

Decided while building it:
* *A colour is a list of four whole numbers written as JSON* (`[255, 255, 255, 51]`): the engine's own shape, and the same text whatever the fourth number means (gray for tint, intensity for flash).
* *Transfer Player keeps the numbers for the map and the position,* with `designation=variables` saying that they are variable IDs. Names from `System.json` stay out of version 1.
* *Condition kinds that occur in no real game stay `raw`* (timer, actor, enemy, vehicle, weapon, armor); they get words when a project needs them.
* *Left out:* Set Movement Route (205) and its display lines (505), a larger design of its own; the other Change/Set commands.

Checked locally on real games (not committed): every one of these commands and every condition kind in both games prints with words (game 2: 6,114 Fade Out, 5,758 Fade In, 8,033 Flash, 2,438 Shake, 2,082 Transfer Player, 1,772 character conditions, 403 Tint); every list reads back exactly.

## 2026-12-03: the file extension of the readable text is `.rpgsa`

What: the text of `Map014.json` is `Map014.rpgsa` (RPG Story Adjuster), not `.txt`. The golden files of the corpus are renamed the same way. Nothing writes these files yet.

Why: editors choose colours, folding and indentation by file extension; a `.txt` file cannot be told from any other note. The header line `#! rpg-story-text 1` stays, for tools that look inside the file.

Left out: `.story.txt` (editors match the last extension, so it would still be plain text) and `.rpgstory` (longer, and nobody asked for it to be spelled out). Editor support itself is on the roadmap in Phase 7.

## 2026-12-03: the changes of state, Battle Processing and a few more

What: words for Change Gold, Items, Weapons and Armors (125 to 128), Change Self Switch (123), Change Transparency (211), Change Name (320), Change Actor Images (322), Change Party Member (129), the four enable/disable switches (134 to 137), Set Event Location (203), Scroll Map (204), Rotate Picture (233), Input Number (103), Select Item (104), Change Battle Back (283), Open Save Screen, Game Over and Return to Title (352 to 354), and Battle Processing (301).

Decided while building it:
* *`+=` and `-=` for gold and items,* the same operators as Control Variables; the amount is a whole number or `variable N`. The engine's "include equipment" flag of weapons and armors is `include_equipment=true|false`.
* *Battle Processing is a block only when it has an escape or lose branch* (as the table already says); the printer asks the same words for the opener either way.
* *Every parameter is named* where there is more than one, even when the parameter order would do, so the text reads without the manual (`change name actor=36 name="..."`).
* *Left out:* Shop Processing (302) with its item lines (605), Set Movement Route (205) with its route lines (505), and the actor changes 311 to 318. They are the only commands still `raw` in the two real games (about 2% of the lines); each needs a design of its own.

Checked locally on real games (not committed): in game 2 only movement routes (16k lines) and shops (1.3k) stay raw, 17,238 of 787,618 lines; every list reads back exactly.

## 2026-12-03: movement routes

What: `routes.py` writes Set Movement Route (205) and its display lines (505) as one block, `set movement route ... end route`, with one line per route command.

Decided while building it:
* *The route is written once.* In all 3,448 routes of the two real games, the 505 lines are exactly the route's commands without the final `{"code": 0}`, each as `[command]`, at the command's own indent. So the text carries the route only and the parser rebuilds the 505 lines. The printer proves it: it uses the block only if `build` gives back exactly the file's parameters and 505 lines, else the command and its lines stay `raw`.
* *The editor's route commands have two canonical shapes:* `{"code": N, "indent": null}` without parameters and `{"code": N, "parameters": [...], "indent": null}` with them. Any other shape (for example `"indent": 0`, or no `indent` at all, which 218 route commands in game 2 have) is a `raw` line holding the whole object as JSON, so it still reads back exactly.
* *` list_last`:* eight routes of game 1 have their object keys in the order repeat, skippable, wait, list. A flag after the head line records that order; any other order stays `raw`.
* *Words in the editor's names,* the same table of movements as the editor's list; `switch ON N` / `switch OFF N` (not `set switch`) so that a line inside a route cannot be mistaken for an event command.
* *Left out:* Shop Processing (302 and its 605 lines) and the actor changes (311 to 318).

Checked locally on real games (not committed): all 3,448 routes print as blocks; the only `raw` lines left in game 2 are shops (1,267), the 218 unusual route commands (one line of JSON each) and six more; every list reads back exactly.

## 2026-12-03: the `print` command

What: `print PROJECT --file NAME [--event N [--page N]]` writes the text of one data file, event or page to the console; `print PROJECT --out FOLDER [--file NAME]` writes one `.rpgsa` file per data file into a folder. The logic is `printout.py`; `cli.py` only reads the arguments.

Decided while building it:
* *A whole project needs `--out`.* Hundreds of thousands of lines on the console help nobody. One file or one event may go to the console.
* *The target folder must be outside the game's data folder* (the folder, or inside it, is refused), because nothing but `apply` writes into a game. A folder next to `data` in the project folder is allowed. Existing `.rpgsa` files of the same name are overwritten (they are derived); nothing else in the folder is touched.
* *A part of a file (`--event`, `--page`) is for the console only* and cannot be combined with `--out`: a text file must hold the whole data file, or the parser would take a missing event for a deleted one.
* *A data file that cannot be read is a problem, not a stop:* the others are still written, the problems are listed and the exit code is 1.
* *Files with no command list* (Enemies.json) are not written.
* *UTF-8, line feeds only, on every platform;* the console output may lose characters the console cannot show, so the help says to print to files for exact text.
* *`tests/golden/families.rpgsa`:* one list with every kind of command, built from the tests' own tables, so the golden test of the printer covers every family and the file doubles as a sample for editor support.

Checked locally on real games (not committed): all 313 files of game 2 (875,570 lines) print in about 14 seconds; only 1,491 commands (shops, the 218 unusual route commands and a few more) are `raw`.

## 2026-12-04: shops, and four hardening changes to `print` after review

Shops: Shop Processing (302) and its item lines (605) are one block, `shop purchase_only=... item N ... end shop`, built like the movement routes: the editor keeps the first good in the command and the others as 605 lines, so the text lists all of them and the parser rebuilds the lines. Goods are `item|weapon|armor ID` with the standard price, or `price=N`. In the real games every 605 line has the shape the rebuild gives back; anything else stays `raw`. The author's own files showed 302/605 as the commands still raw.

`print`, after CodeRabbit's review of the pull request:
* *Files are never written through a link.* Each text file is written to a new file next to its destination and renamed over the name, so a link (or a hard link to a data file) at that name is replaced, not followed. Left out: refusing links (a link that points at a data file would then block printing instead of being harmless).
* *The target folder is compared after resolving links,* so a link to the data folder is refused like the folder itself.
* *Walk problems reach the user.* A page whose `list` is not a list is reported as a problem (exit code 1), for the folder and for one file on the console, instead of being left out silently.
* *`--out ""` counts as `--out`* when checking the options that cannot be combined.

## 2026-12-04: name input, and route commands with other indent shapes

What: Name Input Processing (303) is `name input actor=N max=N`. A movement route command whose `indent` is a whole number, or is missing, has words and a suffix: ` @indent=N` or ` @noindent`; the editor's own shape (`"indent": null`) has none.

Why: the author's print of game 2 showed 224 `raw` lines. Six were 303, which had no words. The rest were route commands that other tools wrote with `"indent": 0` or without `indent`; the printer had kept them `raw` because the editor's shape is the only one it was sure of. They are plain commands, and the whole game now prints with no `raw` line (checked locally: 313 files, same 875,962 lines, 24,500 lists read back exactly).

Left out: a flag on the route's head line instead of a suffix on each command (routes mix shapes, and one wrong guess would change bytes); a general suffix for any key order (anything else stays `raw`, exact but unreadable).

## 2026-12-04: the parser (Phase 5, first part)

What: `parser.py` reads the text of a data file into lists of records: `parse_text(text)` for a file, `parse_commands(lines)` for one list. `ParseError` carries the line and the column. `tests/mini_reader.py` is deleted; the tests that used it now use the parser. Nothing in the command line uses the parser yet.

Decided while building it:
* *Say it again.* A friendly line, a route and a shop are read with the printer's tables and then said again; the line must be exactly the one the printer writes. The readers of `forms.py` are looser than the writers (they only have to read what the writers write), and a parser that accepted `wait 05` would be accepting text the printer can never produce. The error says the line to write when it can.
* *Strict on the structure, free on the JSON.* Sections, closers and `raw` structure lines have to fit the block that is open, in order. The spacing inside the JSON of a `raw` line is free, because the value is the same.
* *No spaces at the end of a line* (outside text lines). An editor that trims them changes nothing; a stray space is reported with its column. Relaxing later is compatible, tightening is not.
* *Control characters in a text line are refused,* with "write it as `raw`": the printer would have written such a line as `raw`, and a tab typed by mistake in dialogue should not slip in. A test sweeps the characters and checks that the parser and the printer agree.
* *The parser does not look at the project.* Names in headings, which events exist and which pages changed are for `apply-text`.
* *The text format's name and version live in `textformat.py`,* so that the printer and the parser do not import each other (pipeline.md).

Checked locally on real games (not committed): every list of both games reads back exactly (24,500 lists of game 2 in about 27 seconds with the printing, 501 of game 1; 0 differences).

Left out: a lenient mode that guesses (a missing `end if`, a wrong `when` number): it would turn a typo into a different event.

After CodeRabbit's review of the parser pull request (all three findings were valid):
* *A command cannot come between `show choices` (or `battle`) and its first part.* The records would have had the right shape but the wrong structure. Commands, text heads, routes and shops now need an open body.
* *An event, troop or common event appears once,* even if its second heading has other pages. The check by page became redundant (page numbers must grow inside one heading) and was removed.
* *A negative command number is accepted in `raw` lines.* A damaged file can hold one, the walker keeps it as an unknown command, and the printer writes `raw -1 []`; the parser had refused it. Left out: making the printer write such lists as `raw list` (two ways to say the same thing).

Second round of review on the same pull request (three minor findings, all valid):
* *Numbers the printer cannot write are refused* (`1e999` reads as infinity in Python). The strict JSON reader now lives in `textjson.py` (`STRICT`: no repeated keys, no `NaN`, no overflow) and is used by the parser and by the `raw` lines of a movement route; a route command that cannot be read is reported at its line like any other.
* *A `raw` line for something that has words is refused,* with the words to write. Before, `raw 230 [30]` and `wait 30` both read as the same record, two spellings of one command. Applies to commands, sections, closers and text continuation lines. Not done: the heads `raw 108`, `raw 355`, `raw 205`, `raw 302`, where knowing what the printer would write needs the lines that follow; they read as the same records either way (written in `syntax.md` as a known gap).

## 2026-12-04: `check-text`

What: `python -m rpg_story_adjuster check-text PATH...` reads `.rpgsa` files (a file, or the `.rpgsa` files directly in a folder) with the parser and prints, per file, `fine` or `file:line:column: what to do`. Exit code 0 when every file reads, 1 when any does not, 2 for a path that is not there or a folder with no `.rpgsa` file. Code: `checktext.py` (library), `cli.py` (thin).

Why: the parser has no use for a person until `apply-text` exists, and `apply-text` is the large and risky piece. A read-only check lets the author edit printed files now and find what the parser would refuse, which is also the best test of the parser's messages.

Decided: the `file:line:column:` form, because terminals and editors (VS Code, Vim's quickfix) turn it into a jump. A file that is not UTF-8 is reported at the character where the bad byte is, with how to save it. The first mistake of each file only (the parser never returns part of a file; fixing and running again is the loop). No project argument: whether event 12 exists is for `apply-text`.

Left out: a `--project` option that also compares headings and names with a game; reporting several mistakes per file (needs a parser that recovers, which would mean guessing); recursing into sub-folders (`print --out` writes a flat folder).

Checked locally (not committed): the 313 files printed from game 2 are all `fine` (every file, ~30 seconds); a misspelled word in an edited copy is reported at the right line and column, exit code 1.

After CodeRabbit's review of `check-text` (two minor findings, both valid):
* *A folder that cannot be listed* (no permission) is now a message and exit code 2, not a traceback: the whole file selection is guarded for `OSError`.
* *Thousands of digits in a number* made Python's own limit on `int()` raise a plain `ValueError` out of the parser, which would have stopped the whole run before the other files were reported. It is now a located `ParseError` in the parser (header version, event number, page number, `raw` code, `when N`, raw-list records), so the parser keeps its promise to raise only `ParseError`; a huge version number is reported as a newer version.

## 2026-12-05: the text remembers what it was printed from (`#! base`)

What: `print` writes a second line, `#! base sha256:<hex>`, the fingerprint (`fingerprint.py`) of the command lists of the data file the text came from: each list's place in the file and its JSON, in file order, nothing else. The parser reads it (`ParsedFile.base`) and refuses a damaged one at line 2; a missing one reads as "no base". `check-text` says when a file has none. The format version stays 1.

Why: `apply-text` has to tell "you edited this list" from "the project changed since you printed". Without a memory in the text it cannot: old text would look like an edit of every list that changed in the meantime, and applying it would silently revert the editor's save or an `apply` renumbering. With the fingerprint it compares the project's lists as they are now with the lists the text was printed from, and refuses on any difference. (Agreed with the author 2026-12-05, with the rest of the `apply-text` plan; see the plan document in the project.)

Decided:
* *Event logic only,* not the whole file's bytes: moving a tile or renaming an event in the editor changes the file but not what a text edit can touch, so it must not make the text stale. Page conditions, names and everything else outside the command lists are outside the fingerprint, as they are outside the text.
* *Optional and a comment,* so no version bump: an older reader treats it as a comment and ignores it, and every text the printer wrote before is still valid (it reads as "no base"). A text without it is read and checked but, later, refused by `apply-text`. **One exception, found in review:** a second line that starts with `#! base` is now reserved. A hand-written comment such as `#! base notes` on line 2 was valid before and is now refused as a damaged base. Kept on purpose: a damaged hash (a character lost, upper case, another algorithm) should be reported at once, with its line, instead of reading silently as "no base" and failing later with a vaguer message. The printer never wrote comments, so no printed text is affected, and the message says what to do.
* *Only on line 2.* A `#! base` line anywhere else is an ordinary comment, so a pasted line cannot change meaning.
* *A text for one event or page carries the base of the whole file,* because staleness is about the file.
* `printout` decided "this file has no event lists" by counting lines; it now looks at what the lines are (the base line made the count wrong).

Left out: a hash per page (so that the refusal could name the pages that changed; the text would carry thousands of hashes); a hash of the file bytes (stale after every tile edit).

Checked locally on real data (not committed): game 2 prints 313 files with a base each (17 s), all read back and pass `check-text`; changing a tile in a copy of Map014 leaves its fingerprint as it was.

## 2026-12-05: `apply.py` is split into "what to write" and "how to write it safely" (pure refactor)

What: the steps every operation shares (check the signatures, take the backup and manifest, write each file atomically, run the check, roll back on any failure) moved out of the renumbering code into one `_run(data, job, when, writer)`. What is particular to an operation is a small frozen `_Job`: the signatures to check, a function that makes the new bytes, a function that proves the result, the extra manifest fields, which files count as "known", and the sentence for "nothing to change". `apply_plan` now builds a `_Job` for renumbering and calls `_run`. `undo_operation` is untouched: it never knew about switches or variables, only about files and their hashes.

Why: `apply-text` (the next two pull requests) must reuse backup, rollback and Undo as they are. A second copy of the safety code would be the most dangerous code in the project written twice. Doing the move first, alone, means a reviewer can check it as a move (CONVENTIONS: moves and behaviour changes are separate).

Decided: no behaviour change. The manifest gets no new field yet; the operation-kind field (with `min_reader_version` 2) comes with `apply-text`, where it is needed and can be tested.

Checked locally (not committed): the old and the new code, run on the same copies of a project, give byte-identical results for apply, Undo, a forced write failure with rollback, a stale plan and a file that appeared after the plan; the only manifest difference was the `undone` time stamp. New unit tests run the shared steps with a made-up kind of operation (backup, own manifest fields, rollback on a failed check, the "nothing to change" sentence, the "appeared" check only when asked for). Not checked here: Windows, CI.

## 2026-12-06: `plan-text`, the read-only half of `apply-text`

What: `python -m rpg_story_adjuster plan-text PROJECT PATH...` reads `.rpgsa` files and a project and says which command lists the text would change, and why it refuses when it refuses. Code: `textplan.py` (`make_text_plan`, pure apart from reading), `report.py` (`render_text_plan`), `cli.py` (thin). Exit code 0 when the text can be applied (also when there is nothing to change), 1 for a refusal, 2 for a path or project that is not there. It writes nothing.

Why: `apply-text` is the one new piece that writes to a game from text. Everything it decides (what is dirty, what is refused, what the new bytes are) is made first, here, where a mistake costs nothing and the author can look at the preview; `apply-text` then only carries the plan out through the safe steps of `apply.py`.

Decided:
* *Order of refusals:* parse every text first (a mistake stops everything, with line and column), then per data file: it must be an editable one, named once; the base check; then matching. A stale file is refused before its lists are matched, because a mismatch in lists of old text is noise.
* *Match by file, ID and page, and by heading name.* A name that differs is refused, once per event. Missing events or pages in the project are refused; events or pages left out of the text are never touched.
* *Dirty means `same_json` differs* from the list as the file has it (not from the lists the walker kept): a project list with entries the walker skipped is a `raw list` in the text and is compared as the file has it.
* *The dry run is part of the plan.* `patch_lists` runs in memory on the bytes that were read, so a file the strict reader refuses (duplicate keys) or a list that cannot be written is refused by the plan, not at apply time. The plan keeps the signature of each file it read and the patches for `apply-text`.
* *The preview is printed by the printer,* old and new, and diffed as text (`difflib`), so what is shown is what the text says. The printer got two small public helpers for it (`list_owner`, `print_list`); `checktext.read_text_file` was split out of `check_file` so both read a file the same way.
* *Warnings never block:* a switch or variable above the game's last (from `System.json`) and a call to a common event the project does not have, counted only when new in the list (the old list is compared), so an old oddity is not repeated.

Left out: showing the lists that did not change; a `--confirm` for warnings (they are information); editing page conditions or names; plans across text for files the project lacks.

Checked locally (not committed): the printed corpus, read back unedited, changes nothing for every file; an edited text previews as one changed list. Not checked here: Windows, CI, a real game (the author's `femu0_data` with `print --out` then `plan-text` is the test to run).

After CodeRabbit's review of `plan-text` (five minor findings, all valid):
* *A refused plan carries nothing.* When any file is refused, `make_text_plan` returns only the refusals (no changes, patches, signatures or files), so a library caller that forgets to look at `ok` cannot apply half of it.
* *The strict reader also runs when nothing changed.* The dry run skipped files with no changed list, so a file with a duplicate key was accepted when the text was unedited. `parse_with_spans` now runs on every named file before the clean return.
* *Movement route steps are warned about too:* Switch ON and OFF (codes 27 and 28) inside Set Movement Route (205) and its step lines (505), read from the route step table.
* *Guide:* warnings are only about what is new in the list; no common-event warnings when `CommonEvents.json` cannot be read or is not a list.

First run on a real game (the author's, 313 files printed by an older version, so none had a base line): `plan-text` refused all of them, correctly, but printed the same sentence 313 times. The report now lists the first 8 refusals, then "... and N more, most likely for the same reason", and when a `#! base` line is missing it says to print again (`print --out` overwrites the files in the folder). The plan itself still holds every refusal.

## 2026-12-07: `apply-text` (PR 4 of the plan)

What: `python -m rpg_story_adjuster apply-text PROJECT PATH...` makes the text plan (`plan-text`), prints it, and carries it into the project through the same safe steps as `apply`: signature check of every named file, lock, backup (the copies of the originals are read back and compared, then the manifest is written), `patch_lists` per file, signature check right before each write, atomic write, rollback on any failure, Undo. Code: `apply.py` (`apply_text_plan`, `_text_job`, `NothingToApply`), `textverify.py`, `cli.py`.

Decided:
* *Reuse, not copy.* The text operation is a second `_Job` for `_run` (PR 2). No safety step is written twice.
* *Gate R4 re-reads the project and trusts nothing from the plan.* (a) the set of files in the data folder is the same, every unnamed file and every named-but-unchanged file has its checksum, every changed file has the checksum of the bytes written; (b) every changed list equals the text's list (`same_json`); (c) each changed file is printed and parsed again and each changed list read back equals the text's; (d) no read problem that was not there before. The "before" state is taken under the lock, right before the first write. (b) and (c) cannot fail while `patch_lists` is right, because (a) already pins the exact bytes; they are there for the day it is not, and a test makes `patch_lists` wrong on purpose to show that (b) sees it.
* *Manifest schema 2.* New field `kind` (`renumber` or `text`). Text operations write `schema_version` 2 and `min_reader_version` 2, so an older tool refuses them with "update the tool" instead of guessing; renumbering operations keep 1, so older tools can still undo them. A manifest without `kind` is a renumbering operation. The manifest records the number of changed lists and per file, never the path of a text file (no local paths in project files).
* *The plan is made before the lock, checked inside it.* The signature check under the lock is what makes this safe, as for `apply`. The preview printed is the plan that is applied (one plan, not two).
* *No `--confirm`.* Warnings of `plan-text` are information, not a gate; the person has read the preview, the backup and Undo exist.
* *After an apply the text is stale* (its base is the old project), so it cannot be applied twice. That is the base fingerprint doing its job, and the output says to print again.
* *Nothing to change is not an error:* exit 0, nothing written, no backup folder.

Left out: applying only some of the changed lists (`--only`); a dry-run flag (`plan-text` is it); adding or removing events and pages.

Checked here: 602 tests, including injected write failures (first file, second file, a torn write), an editor save between two writes, a changed unnamed file, a file that appears, a lock left over, a wrong patcher, undo after apply, an old manifest without `kind`, and the corpus with every command shape. Mutation check: switching off part (a) of the check fails five tests; switching off (b) fails the wrong-patcher test. Not checked here: Windows, CI, a real game. (The author's smoke test, R5, was run the day after and is recorded under "R5 smoke test of `apply-text`" below.)

After CodeRabbit's review of `apply-text` (three minor findings, all valid):
* *The decision entry overstated the backup check:* the copies of the original files are read back and compared; the manifest is written after that, not read back before the first write. Corrected above.
* *An unreadable data folder is an error, not a traceback:* `textverify.capture` (run under the lock, before the first write) now reports an unreadable folder or project as `CheckFailed`, and `_text_job` turns that into an `ApplyError` saying nothing was changed.
* *Read problems are compared without list positions.* A problem's sentence contains the index of the entry in its list, so a command added before an unreadable entry made the old problem look new and the apply was rolled back for nothing. `_problem_key` replaces the index after `list` with `*` and the check compares counted keys: the same problem moved is not new, an additional one still is. The test (an unreadable entry in a list, a command inserted before it) fails with the old comparison.
* *A removed problem must not cancel a different new one* (a second CodeRabbit comment, on the fix above). With positions left out, replacing the unreadable `"bogus"` by a command and adding a `null` gave the same key, so the new unreadable entry passed. The key now also holds a short fingerprint of the offending value (read from the file, only for files that have a problem). The same entry moved is the same problem; a different one is new, even when the walker words it the same. An entry that is replaced by another unreadable one is therefore refused: the conservative side.


## 2026-12-08: editor support for `.rpgsa`

What: `editors/vscode` (TextMate grammar, language configuration with indent rules, `package.json`) and `editors/vim` (syntax, ftdetect, ftplugin, indent), written by `scripts/make_editor_support.py` from `rpg_story_adjuster/editorwords.py`.

Decided:
* *Generated, checked in, checked by a test.* The words come from the same tables as the printer and parser. Tests fail if the files are stale, and if any line the printer writes (corpus) or the syntax page shows starts with a word the vocabulary lacks. A new command therefore cannot be added without the colours knowing it.
* *Line-start words are matched as whole phrases, longest first* (`end common event` before `end`), so a command is never coloured as its prefix. Vim lists the line-start rules last because the later match wins.
* *No language server now.* It needs the parser as a library and a separate package; it stays an open box on the roadmap.
* *Install by copying a folder.* No marketplace publishing, no signing; the extension is `private`.

Left out: semantic colours (an unknown switch number), folding rules beyond indent, other editors.

Checked here: Python `re` on the grammar patterns (compile, line starts, message codes, indent rules), and real Vim 9.1 (file type, syntax groups on a sample, indent function not exercised). Not checked here: the real VS Code tokenizer (the npm registry is unreachable here), Windows, CI. The author checks the colours in VS Code.

### R5 smoke test of `apply-text` (recorded 2026-12-08)

The author ran the whole path on a real game on 2026-12-07: `print --out`, edit one line of dialogue in a map's text, `plan-text`, `apply-text`, open the changed game (the edited line was shown in the game), then `undo` (the project was put back). The manifest said `kind` text, schema 2. Result: worked, no problems. The game is the author's own and is not named here. This is the R5 check of the JSON → text → JSON round trip for a one-line edit; range splitting (the other Phase 5 item) is not done, so Phase 5 stays open.

After CodeRabbit's review of the editor-support pull request (8 comments, all valid):
* *The extension's version is a release file.* `editors/vscode/package.json` is in `version-files.json`, so `node scripts/version.mjs set X` changes it and the generated-files test keeps passing; before, a release would have failed that test.
* *A plain `battle` line (no escape or lose branch) opens no block.* `editorwords` has `conditional_openers`; both indent rules increase only if the line has `can_escape=true` or `can_lose=true`.
* *Vim `indentkeys` has every full closer and divider phrase* (`0=end\ if` ...), so the line is re-indented after its last character.
* *The Vim test escapes its paths* (spaces, commas, apostrophes), and also checks the indentation of battles and `if`/`else` in real Vim.
* *Docs:* the packaging needs Node 22 or newer (the pinned `vsce` is not reliably usable with Node 18); the Vim steps say to enable `filetype plugin indent on` and `syntax on`; an installed VS Code extension is updated by building and installing the `.vsix` again.
* *The battle flags are read before the extras.* A plain `battle ... can_lose=false @{"note":"can_lose=true"}` must not indent: both indent rules look for the flags only in the text before ` @{`. The tests and the Vim run have this line.
* *The `.vsix` has a fixed file name* (`--out rpg-story-text.vsix`), so the install and update steps do not depend on the version.

## 2026-12-09: reassign splits ranges

What: a Control Switches or Control Variables command whose range contains an old number (`switch 5 to 15`, old 10) becomes several commands in the same place: `5 to 9`, `47`, `11 to 15`. `plan` shows it (a section of its own), `apply` writes it.

Decided:
* *Same list, same order.* The pieces replace the command at its index, copy it (key order, `indent`, every other parameter, so a Control Variables operand is the same in each piece) and only change the two range numbers. The game sets IDs in increasing order, and so do the pieces, so even a script operand that reads an ID set earlier in the range sees the same values. A moved ID is a piece of its own, written at its old place in the order.
* *The plan carries the new lists.* `plan.patches` is a `ListPatch` per command list that holds a split, with the number edits inside that list already made (a route step's number, the operand of the same command). Every other edit stays an `IntPatch` (`plan.int_changes`). Apply runs `patch_lists` first and `patch_ints` second on the result; each proves that nothing else changed. The old list in the patch is the one the plan read (the records' own dicts), so a file that changed since is refused by the list patcher as well as by the signature check.
* *No new confirmation, no new manifest schema.* A split range is no longer "left on the old number", so it does not need `--confirm`. The manifest stays schema 1 (undo only needs the files and their checksums); it gains a `splits` count that older readers ignore.
* *A range that contains a new number still blocks it,* unless the plan moves that number too (then the range is split and the number leaves it: a swap inside one range works).
* *Check after writing:* the old number is in no range and has no uses; a new number has the uses that moved to it, and a split ID counts as a command of one ID (two numbers).
* *Fallback:* if a list cannot be rebuilt from the records (an element the reader skipped, also a trailing one: `CommandList.size` is the length in the file), its ranges stay listed as before and the plan says so. A range that stays unsplit and holds a *new* number is a conflict (the exemption for moving numbers is only for ranges that really are split).
* *Control Variables reads its operand once for the whole range* (the game computes the value before the loop). Splitting is therefore refused (the range stays, with the reason on its line, and needs `--confirm`) for a random operand (one draw per piece), a script operand (one run per piece), and a variable operand that any piece sets (a later piece would read the changed value). Constant and game-data operands, and a variable operand outside the pieces, are copied into every piece. Control Switches sets one value and is always split. An operand that moves with the split is read by every piece: the check after writing adds those copies (`Split.copies`).

Left out: merging neighbouring ranges that happen to touch afterwards; splitting for ranges in text (`apply-text` already writes whatever the text says).

Checked here: unit tests on pieces (including a randomised check that the IDs set and their order stay the same), plans, apply, undo, and the byte-for-byte checks on a test project; the CLI run by hand on a test project. Not checked here: Windows, CI, a real game (the author's smoke test: split a range in a real map, open the game, undo).

## 2026-12-10: the explorer model comes before the window

What: `explore.py` (pure) and the `explore` command, before any Qt code.

Decided:
* *The window is a view.* The tree, the source map and the inspector data are plain functions with unit tests; the window (PySide6, in a package of its own, as in the sibling project) only shows them. PySide6 cannot be installed where this was written, so everything that can be tested without it is, and the window gets a smoke-test step that the author runs on Windows.
* *The source map is computed, not matched.* A node's `records` come from `blocks.record_count` (what `lower` writes) and its `lines` from `printer.node_lines` (what the printer writes); both walk the same lifted tree. Tests check, on a corpus with every block shape, that the ranges are contiguous, nested, start on the right line and end blocks on their closer record. If a block's pieces ever failed to add up, it would be shown as one command rather than with a wrong map.
* *The text range is relative to the list's own text* (a page printed alone, no indent), not to the whole `.rpgsa` file: the file's heading lines and indent depend on the event, and the window shows one list at a time.
* *Skeleton first, commands when opened* (`build_tree`, `list_nodes`), so a big project opens quickly.

Left out: movement routes of pages as tree nodes, partly understood commands as a mark of their own (only `raw` is marked), search, any editing.

Checked here: unit tests and the command on test projects. Not checked here: Windows, CI, a real game (the author runs `explore` on one), and the window itself (not written yet).

## 2026-12-11: the window is a separate package, read-only first

What: `rpg_story_window/` (PySide6) with the tree and the inspector.

Decided:
* *Separate package, as in the sibling project.* The core stays standard-library only; the window imports it, never the other way round. Without PySide6 the window says how to install it and the command line is untouched.
* *The window decides looks, `viewmodel.py` decides content.* Records, text and the ranges to mark come from `explore` through `viewmodel`, so they are unit-tested without Qt. The records pane shows the file's own entries as one compact JSON line each, so the line numbers match the source map.
* *Read-only.* No code path in the window writes to a project. Preview and apply come later and will go through `plan` and `apply` like the command line.
* *Tested in two layers.* A stand-in for PySide6 in the unit tests (CI has no Qt), and `smoke_test_qt.py` for the real thing, run by hand on Windows. It also proves that opening and selecting change no byte of the project.

Left out: scan results, preview, apply, search, editing, a settings file (recent projects).

Checked here: unit tests on the view model and on the window code against the stand-in; the smoke test compiles. Not checked here: real PySide6 (cannot be installed where this was written), Windows, CI, a real game. The author runs the smoke test.

## 2026-12-11: scan results in the window are the scan, one row per use

What: a Find where used bar and list in the window; clicking a row selects the command in the tree.

Decided:
* *No second scanner.* `viewmodel.find_uses` calls `scan.scan` and words each row with `report.describe_*`, which `report.render` now uses too, so the command line and the window cannot word a use differently (the existing report tests pass unchanged).
* *A use finds its place by its path, not by its text.* `locate` matches the path of the hit against the list paths of the tree's pages and follows the record numbers down the blocks. A movement route step (inside command 205) lands on its 205 command. A page condition lands on the page. The result is child positions, so the window needs no node identity across the lazy fill of a page.
* *Not in the tree is said, not hidden:* a use in a page without commands, or in a file the tree does not list, gets a line in the status bar.

Left out: naming switches and variables from `System.json` in the picker, grouping the rows by file, replace or change from the list (the plan and apply stay on the command line).

Checked here: view model tests (rows, heading, every use located; a use in a command lands on a command node whose records hold it, not on its page; a condition lands on its page), the window code against the PySide6 stand-in, the full suite. Not checked here: real Qt (the new smoke-test step is for the author to run on Windows), a real game.

## 2026-12-12: the picker takes names, and the tree has a search box

What: `project.system_names`, an editable picker (number or name) for the finder, and a filter above the tree.

Decided:
* *One editable box, not a list of 5000.* Only the named entries of `System.json` are listed (most slots are empty); a typed number always works. The number is the leading digits of the text, so a picked "10  Met the innkeeper" and a typed "10" are the same.
* *The name is shown in the heading, never used to search.* Nothing in an event refers to a name; the scan is by number as before.
* *The tree search matches titles only and covers what is loaded.* Commands of a page that was never opened are not read, so they are not searched (the user guide says so); reading every page just to filter would defeat the lazy tree. A matching row shows everything inside it.
* `system_names` never raises: a missing, broken or odd `System.json` gives no names.

Left out: searching command text across the project, replacing names, showing names next to numbers inside the commands' text (the printer's `named values` are a separate question).

Checked here: unit tests (names, parse, picker and filter against the stand-in). Not checked here: real Qt, the completer's behaviour (the smoke test has a step for the picker and the filter), a real game's `System.json`.

## 2026-12-12: the patcher reads files with the C reader and locates only what it changes

What: `fastjson.py`; `patch_ints` and `patch_lists` use it instead of `span.parse_with_spans` (still used by `check` and `textplan`).

Why: on a real game the Apply step took minutes. A profile of a synthetic project (7.6 MB in 4 files, 1.1 million values) showed about 90% of an apply in `parse_with_spans`: a pure-Python reader that runs four times per changed file (before and after, for lists and for numbers) at about one second per megabyte.

Decided:
* *Same strictness, checked by comparison.* `load` refuses what the old reader refused (duplicate keys, NaN and friends, control characters, bad escapes, bad UTF-8, trailing data, depth over 64; brackets inside strings are not depth). `tests/test_fastjson.py` compares the new code with copies of the old (`tests/reference_span.py`, `reference_patch.py`) on 400 generated documents (values, every byte range), 300 documents damaged 18 ways (accepted or refused alike), and 600 generated patches (same bytes or the same refusal, same words). Switching off the depth check or the duplicate check makes the test fail (tried).
* *Locate, do not span everything.* The patcher needs the ranges of the few arrays or numbers it replaces. `locate` decodes past the siblings with `raw_decode` (C speed) and stops when nothing more is wanted.
* *The proof compares two writings.* "Nothing else changed" is now a comparison of `json.dumps` of the expected and of the re-read document, which tells apart 1, 1.0 and true and the key order, at C speed. When they differ, the old recursive walk runs to say exactly what differs (the same messages as before).
* *Left as it was:* `span.py` (used by `check` and the text plan's dry run), the verification scan after writing, the plan itself.

Measured here (not on a real game): apply on the synthetic project 11.7 s to 3.5 s; the rest is the rescan that proves the result and the plan. The time on the author's game is the thing to compare.

## 2026-12-12: reassign and Undo in the window, through the same functions as the command line

What: Preview change… (a dialog), Apply, and Edit → Undo last change… in the window; `viewmodel.preview_change/apply_change/undo_last`.

Decided:
* *No second writer.* The window calls `make_plan`, `apply_plan` and `undo_operation`; all the backup, signature check, rollback and proof stay in `apply.py`. The view model turns their refusals into sentences (`Outcome`) so the window shows them in a message and never a traceback.
* *The preview is a fresh read.* `preview_change` reads the project again (with signatures) instead of using what the tree loaded, so a file saved by the editor since the tree was opened is caught at the preview or at apply, not silently overwritten.
* *The button rules are one pure function* (`apply_enabled`): the plan can be applied, and a plan that asks for confirmation (uses left behind, incomplete search) needs the box ticked. The dialog only shows it.
* *Reload after every write.* After Apply and after Undo the window opens the project again; no part of the old tree is trusted.
* *No keyboard shortcut for Undo*: it writes to the project, so it is a menu entry with a confirmation.
* *One change at a time.* The dialog previews one OLD to NEW pair, as the first window version; several pairs and swaps stay on the command line.

Left out: several pairs at once, text edits (the next step), a list of all backups, choosing an older operation to undo.

Checked here: view-model tests on a temp project (preview changes nothing; apply, then undo restores every byte; a taken number, a stale file and a plan that needs confirmation are refused with sentences), window code against the PySide6 stand-in (dialog replaced, `_inform`/`_confirm` replaced), the full suite. Not checked here: real Qt dialogs, a real game; the smoke test has steps for the dialog's buttons and for a change and Undo on a temporary project, for the author to run on Windows.

## 2026-12-13: read each file once, parse it again only when its bytes changed

What: `project.read_parts` / `join_parts`, `read_snapshot(previous, keep)`, `apply_plan(previous=)`, `viewmodel.load(previous)` and `preview_change(previous)`.

Why: on a real game (362 files, 79 MB) reading and walking the project took about 20 s and happened three times per change (preview, Apply's check, the window's reload).

Decided:
* *Every file is still hashed, every time.* Reuse is by checksum of the bytes just read, so a file changed behind the program's back is parsed again and caught by the signature check as before; nothing is trusted from memory.
* *Same results.* A part depends only on its bytes, so a reused part equals a fresh one; tests compare the two.
* Parts without the parsed value are not reused when the value is wanted.

Left out: caching on disk, skipping the hash by file date, a lazier tree.

Checked here: tests that a reuse parses only the changed file and equals a fresh read, that a preview/apply with reuse equals one without, and that a file changed after the preview still stops Apply; the full suite (also with the Windows-like encoding settings). Not checked here: timings on the real game, real Qt.

## 2026-12-13: progress in the window: a callback in the core, a worker thread in the window

What: `progress(text, done, total)` callbacks in `apply_plan`, `undo_operation`, `read_snapshot`/`read_parts` and the view model functions; `rpg_story_window/progress_dialog.py` runs the work in a `QThread`.

Decided:
* *The core only reports.* A plain optional callable, no Qt, called through `project.report`, which drops the callback's own errors (a failing callback must not skip a rollback); a caller that passes nothing gets the same behaviour, and tests compare results with and without it. The messages name the file being read or written, so the person can see what is touched.
* *Worker thread, not `processEvents`.* The work is pure Python and touches no widget; its words travel to the dialog as a queued signal. Calling `processEvents` from inside the core would let clicks re-enter the window half-way through a write.
* *The dialog appears after 0.4 s*, so quick jobs (the small projects, the tests) never flash one.
* *No Cancel button.* Stopping between two writes is exactly what the backup and rollback exist to repair; it is not offered as a normal action. A later version could cancel the read steps only.
* *Panes and menus are switched off, not the window*, so a click cannot start a second job; the window itself stays enabled because the dialog is its child.
* *One replaceable `_run_long`*, so the stand-in tests run the work directly and the real runner is covered by a smoke-test step.

Left out: cancelling, a log of the steps, time estimates (they would be guesses).

Checked here: the callbacks in the core (order of the steps, file names, counts, a refused apply says nothing about writing, results equal with and without a callback), the view model, the window against the PySide6 stand-in (which jobs go through the runner), the full suite. Not checked here: the real thread and dialog; the smoke test has a step for them, to run on Windows.

## 2026-12-14: one read of each command list for all IDs; no cycle collector while reading

What: `scan._facts` (per-list facts kept on `CommandList.memo`), `speed.without_gc`, and two quadratic loops in `plan._splits` made linear.

Why: after #47 the plan (5.4 s) and the scans (5.3 s) were the slowest steps on a real game (821,616 commands). Each scan read every command again, and each read built the project's data under a cycle collector that kept re-walking it.

Decided:
* *Facts per list, not per project.* A list never changes, and a read that reuses a file's earlier walk reuses its list objects, so the facts follow. In the window, after Apply only the changed files' lists are read again; each command-line run builds a fresh walk, so it reads every list once and (like the CLI's Apply, which passes no earlier parts) gains only from the shared read across its own scans.
* *Same result, proven against the old reader.* The old scanner is frozen in `tests/reference_scan.py`; tests compare both for every ID of both kinds on the corpus, on a corpus with every way of naming an ID, and on 60 randomly changed copies. Breaking the new one on purpose makes them fail. The command table is not touched: both readers use it.
* *Plain tuples in the facts, Hit objects built on lookup*, because most slots are never asked for.
* *`without_gc` only around the heavy entry points* (`read_parts`, `scan`, `make_plan`, `_run`, `viewmodel.load`), restoring the previous state also after an error, so it nests.
* The two quadratic loops in `_splits` (every list against every change, every list against every split) became lookups by file and a flag; plans are identical (checked by hash on a 34 MB synthetic project, three pair sets).

Left out: a project-wide index (a per-list one is enough and keeps reuse simple), faster `deepcopy` in the splitter, running reads in parallel.

Measured here (synthetic, 34 MB, 300 maps): read 2.7 s to 1.7 s, plan 4.8 s to 1.6 s, Apply's check 1.4 s to 0.13 s, window reload 6.3 s to 1.7 s. Not measured: the real game.

## 2026-12-14: editing the text of a page in the window

What: `Edit text of this page…` (`text_dialog.py`), `viewmodel.page_text`, `preview_text_change`, `apply_text_change`, a `progress` callback in `apply_text_plan`, and a clearer Undo label for text edits.

Decided:
* *One page at a time.* The window edits the page (or common event) that the selected node belongs to. The text is the one `print` writes for it, header and `#! base` line included, so it is a valid partial text (plan, "Partial text is allowed") and the stale-text protection works unchanged.
* *No new writer.* The edited text goes through the same `make_text_plan` and `apply_text_plan` as `plan-text` / `apply-text`, so the window and the command line cannot disagree about what is accepted, and the backup, check after writing, rollback and Undo are the existing ones. To use the function that reads files, the text is written to a temporary file outside the project and deleted at once; its path is replaced by "your text" in every message.
* *The editor is a dialog, not the text pane.* The text pane keeps showing the page with the selected command marked; editing a copy in a dialog cannot desynchronise the panes. After a refused preview, a closed preview or a failed apply the editor opens again with the text as typed, so a mistake never costs the person their edit. Closing with changes asks first.
* *The text comes from what the window has read.* If the project changed since, the base check refuses it in the preview, with the usual sentence ("changed since you printed this text"); the person copies the text, opens the project again (File → Open project…: only that reads the project afresh; reselecting a page uses what the window already has), selects the page again and redoes the edit. No three-way merge (as in the command-line plan).
* *The preview writes nothing inside the project.* The temporary file is made in the system's temporary folder; if that folder is inside the project, the preview is refused with a sentence instead (a scan or preview never writes to a game project). Errors while making or writing the temporary file are a message too, and the editor comes back with the text.
* *The editor remembers the page it started from.* `TextEditDialog(title, text, original=page.text)`: when the editor comes back after a refused or closed preview, closing it without another edit still asks, because the text differs from the page's.
* *Preview and apply reuse the existing dialog* (`ChangeDialog`): `TextPreview` has the fields it reads, and warnings never block, so there is nothing to tick.
* *Same long-job runner:* the check, the apply and the reload go through `_run_long`, and `apply_text_plan` reports its steps ("Reading the project before anything is written", "Writing Map014.json", "Checking the result: reading the project again").

Left out: several pages or files in one editor, a diff view inside the editor, adding or removing events and pages, syntax colours in the editor (the VS Code and Vim files exist for the command-line way).

Checked here: the view model against real projects (an edit previewed, applied, checked, undone; a refused text; stale text; a file changed behind the preview; no temporary path in any message; a failing progress callback), the window against the PySide6 stand-in (which jobs run, the editor comes back with the typed text). Not checked here: the real editor dialog; the smoke test has a step for it.

## 2026-12-15: edit a page in the person's own editor

What: `Edit in your own editor…` in the text dialog, `external_editor.py`, `settings.py`, the Edit menu item `Choose your own editor…`.

Decided:
* *A scratch file, not a watched project file.* The page text goes to a `.rpgsa` file in its own temporary folder outside the game; the program is started on it and the window takes saved text back into its own editor, so the preview, Apply, Undo and the stale-text check are untouched. Nothing new writes to a game project.
* *Polling, not a file watcher.* Many editors save by writing a new file and renaming it, which a watcher on the old file can miss; looking at modification time and size twice a second is simple and the same everywhere. A save with the same text is no news.
* *The window's editor is read-only meanwhile*, so two copies cannot differ; **Stop editing in your own editor** hands the typing back. The last saved text is read once more before Preview and before closing, so a save just before the click is not lost.
* *The program is chosen once and remembered* (Windows has no program for `.rpgsa`). The choice is a list of editors found in their usual install places (`known_editors`: VS Code, Notepad++, Notepad, gVim; no search of the disk) with "Another program…" as the last entry. A console Vim is not offered: it cannot be started without a terminal. `.cmd` and `.bat` files are refused, because they need a shell; it is started with an argument list, never through a shell.
* *UTF-8 only*, with or without BOM, any line ends; anything else is a message and the text stays.

* *The settings file is versioned* (`file_type`, `schema_version`, `min_reader_version`, unknown keys kept); a file from a newer program or of another type is not read and not overwritten, and the window asks again. Saves use a unique temporary file, so two windows cannot overwrite each other half-way.
* *Fail closed.* The scratch file is not made when the game folder cannot be found to compare with the temporary folder (this also tightens the preview). An unreadable last save keeps the session until the person agrees to go on without it, and an unreadable save is looked at again, not skipped.

Left out: watching the game's own files, several pages at once, an automatic choice of editor, a program-specific hand-over (jump to a line).

Checked here: the pure parts by unit tests (names, problems, BOM/CRLF, invalid text, session start/poll/close, the temp-folder refusal, settings). Not checked here: the dialog and the window wiring with real PySide6 and a real editor; the smoke test has a step with a fake launcher.

## 2026-12-15: colours, indentation and themes in the built-in editor

What: `editorstyle.py` (rules, no Qt), `code_edit.py` (highlighter and `CodeEdit`), a colour choice in the text dialog and in View.

Decided:
* *One vocabulary.* The colours come from `editorwords.vocabulary()`, like the generated VS Code and Vim files; a new form in a table is coloured after the next release without a second list to keep. The only list written here is `TEXT_COMMANDS` (the commands with `|...|` lines under them), and a test reads the printed corpus to keep it honest.
* *The rules are pure and tested on the corpus.* Pressing Enter after each canonical line and typing the next line gives the canonical indentation (363 pairs in the golden files); the Qt class only calls them. The smoke test types a small block with real key events.
* *Indentation is help, never a rule.* The parser ignores indentation, so a wrong guess costs nothing; Tab is two spaces (never a tab character, which is the printer's width), and `raw` commands and their continuation lines are left to the person.
* *Three choices, no custom palette:* like the desktop (the window's own lightness), light, dark. The choice is remembered in the settings file and shared by the dialog, the View menu and the window's text pane. Colours are explicit (background and text) so the two themes look the same on any desktop; the tables were picked for contrast on white and on near-black but are not checked against a colour-blindness simulation.
* *One line at a time.* The highlighter has no state across lines, so a page of thousands of lines stays quick; the price is that nothing is coloured by what is above it (an unterminated string colours to the end of its line only).

Left out: a find box, line numbers, bracket matching, a colour picker, auto-closing quotes.

Checked here: the pure rules (colour spans on the corpus, indentation on every canonical pair, themes complete) and the window logic against the stand-in. Not checked here: the real highlighter and keys; the smoke test has a step for them.

## 2026-12-15: diff colours in the preview, fonts, wrapping, line numbers

What: `editorstyle.classify_preview`, `viewsettings.py`, `view_bar.py`, the gutter and the tints in `code_edit.py`, new View menu items.

Decided:
* *Colour what the preview already prints.* The preview text is not changed: the colours read the `+ ` and `- ` marks and the heading line that `report.render_text_plan` writes, so the plan and what is written stay as they were. The command words of a changed line are coloured as in the editor and only the mark and a full-width tint say added or removed, like a Git diff. The number-change preview (`old -> new`) is not coloured: it has no lines to add or remove.
* *The tint is an extra selection, not a character format.* A character format colours only the characters; a full-width selection covers the whole row, also when the line is short or wraps.
* *One `View`, owned by the window.* Every pane and dialog shows the same colours, font, wrapping and numbers; a dialog asks `set_view` to change them, so there is one place that checks a value, remembers it and updates the menu. A value that is wrong keeps the old one, a damaged settings file is the default for that key only, and a save that fails is told once per run (zooming would otherwise ask at every step).
* *Monospaced fonts only,* chosen from the installed ones (`QFontComboBox` filtered), with a one-click return to the system's font. Sizes are held between 6 and 40 points. Zoom is a size change (so it is remembered like the font dialog's) and works in read-only texts.
* *Line numbers beside the editor and the text pane, not the records pane or the properties*: the records pane already prints its own numbers.
* *The smoke test works in a temporary settings folder* (`RPGSA_CONFIG`), so it no longer changes the person's own choices.

Left out: a font fallback list, per-pane fonts, a ruler at a column, word-level highlighting inside a changed line (the next step if it is wanted).

Checked here: the pure parts (preview classification on a real preview of the test project, the view's checks, remembering only what changed, zoom limits) and the window against the stand-in. Not checked here: the tints, the gutter, wrapping, fonts and zoom keys on a real screen; the smoke test has a step for them.

## 2026-12-16: faster first open

What: `project.parse_json` and `Part.non_finite`; a short path for ordinary commands in `walker._Collector.add_list`; `viewmodel.load` no longer walks the parsed data.

Decided:
* *Notice NaN, Infinity and 1e400 while reading.* The reader already converts every number with a fraction or exponent and every `NaN`/`Infinity` word, so the check rides on hooks (about 0.05 s) instead of a second walk of all the data (about 0.7 s of a 3.2 s open). A test compares the flag with the old walk.
* *A short path for the ordinary command* (exactly code, indent, parameters of the right kinds); every other shape still goes through `_record`, so the problem messages are unchanged.

Measured (synthetic 62 MB project, 2 cores): `viewmodel.load` 3.2 s to about 2.0 s. The short path alone gave only about 0.2 s; most of the rest is building one frozen record per command.

Left out: an on-disk cache (unpickling ~96 MB costs about half the parse, it would be large, and loading pickles is a security smell) and reading files in parallel (the result has to be pickled back, which costs about the same). More than 2x needs a different design (records built lazily).

Not checked here: the real game (use `scripts/time_phases.py`).

## 2026-12-16: the words that differ inside a changed line

What: `editorstyle.word_marks` (pure) and a second set of extra selections in `CodeEdit.tint_diff`.

Decided:
* *Pair by position, within a hunk.* A run of removed lines followed by a run of added lines is paired first with first, second with second; extra lines stay whole-line tints. The plan's own diff text is unchanged.
* *Compare words, not letters.* Lines are split into words, spaces and signs and matched with `difflib.SequenceMatcher`, so a changed number marks the number, not half of it. A pair whose similarity is under 0.5 gets no marks (the whole line is the change), and a line over 2,000 characters or 150 words and signs is not compared (the match is quadratic); one preview also has a total budget (150,000 old-words x new-words, summed over its pairs), so many long, repetitive lines cannot make opening the preview slow (found in review: fifteen 1,800-character lines took 4 s).
* *Stronger tint as an extra selection after the line tints,* so it lies on top; offsets are converted to UTF-16 like the colours.

Left out: pairing by best match instead of by position (a moved line is shown as removed and added), marking inside the unchanged context lines.

Checked here: the pure function (cases incl. runs, dissimilar lines, long lines, emoji). Not checked here: how it looks on a real screen; the smoke test asserts the two marked words and their colours.

## 2026-12-16: a list of the backups

What: `apply.undo_blocker`, `viewmodel.backup_rows` / `BackupRow`, `backups_dialog.py`, Edit → Backups of this project…

Decided:
* *Put back any change, through the Undo that exists.* The list calls `undo_operation(project, name)`; there is no second way to restore, so every refusal (a file changed after the operation, a damaged backup copy, a failed rollback) is the same as on the command line. Older changes can be put back only when later changes to the same files were put back first.
* *Say it before the click.* `undo_blocker` reads the files and compares their checksums with the manifest, so a row that Undo would refuse has its button off and a sentence why. It is a look ahead only: Undo checks again under the lock, so a file that changes between the list and the click is still caught.
* *The look ahead makes Undo's own checks that can be made without writing:* the file is as it was before, or as the operation left it (or, after a failed rollback, as the rollback left it), and the backup copy is there and has the checksum of the original. Each file is read once for the whole list, and the list is built in the progress runner (off the screen thread), because a long history of big maps would otherwise freeze the window (found in review).
* *Everything that happened is listed,* including changes that failed and were put back at once, and ones already put back, so the person can see the history; only the ones that still have something to put back can be chosen.
* *One label.* `last_change` and the list use the same words (`_what`): "switch 24 -> 900", "your text edit in Map001.json".

Left out: deleting old backups from the window (a backup is the only copy of the old bytes: removing it is a decision to make by hand), a diff between a backup and the current file, restoring a single file out of a change.

Checked here: the pure parts and the window's logic (stand-in dialog). Not checked here: the dialog on a real screen; the smoke test has a step for it.

## 2026-12-16: keep the place in the tree after a change

What: `viewmodel.place_key`, `MainWindow._place` / `_restore_place`, `open_project(keep_place=True)`.

Decided:
* *Address a row by what it is, not by its words.* The title of a command changes when the command is edited; kind, file, event ID or page number and the record where it starts (not where it ends: adding a command to a page moves its end) are what the file says; two rows of one parent that look alike are told apart by their order. A row that cannot be found (its command was removed, its event deleted) falls back to the deepest row above it that can.
* *Only after a change to the project that is open.* Opening a project from the menu starts at the top as before. The inspector panes and the "where used" list are still cleared (they described the old file); selecting the row fills the inspector again.
* *Order of the restore:* read again every page that had been read (open or closed again: the search looks at their commands), open the rows, read the page of the selected row, then apply the search (which hides and opens rows by what is there to see), then select and scroll, then close what was not open before; the last step always runs.
* *The addresses are kept by the window, not in the Qt rows:* a tuple stored in a row's data comes back as a list on some PySide6 versions (found in review), so the row stores only its integer key and `_trails` maps the key to the address.
* *Scrolling to the selected row opens the rows above it in Qt,* so the rows that were closed before are closed again afterwards (found by the smoke test, where pages were open under closed files).
* *Pages are read as they are opened,* so restoring open pages reads them again; that is what the person had open.

Left out: the scroll position beyond "scroll to the selected row", the text typed in the picker, the "where used" result (its places can have moved).

Checked here: the logic with the stand-in tree (open rows, selected row, fall back, no carry-over to another project). Not checked here: real tree widget behaviour; the smoke test step "change a number…" now asserts the same on the real widget.

## 2026-12-17: edit all pages of an event, or a whole file, in the window

What: `viewmodel.text_to_edit`, `PageText.scope`, the button and menu item say what they will edit.

Decided:
* *Reuse the page's path.* The text of an event or a file is what `print` writes for it, so checking, preview, apply, backup, check-after and Undo are the ones of a page's text: one operation, one backup, one Undo. No change in the core.
* *The label says the scope* ("page", "event", "file"), so the person knows how much is in the editor before opening it.
* *No size limit yet.* A whole big map is a large text; the editor tokenises line by line and was made for that, but the real-game numbers are unknown (see below).

Left out for later PRs (each on its own): several files in one editor (tabs, one preview), search and replace across the project, a find box in the built-in editor (today the person's own editor, chosen with Edit in your own editor, has it).

Checked here: the text of each scope, preview, apply and Undo of an edit in a whole file and in an event (byte-for-byte back), the button labels with the stand-in window. Not checked here: the real editor with a whole map of a real game (size and speed); the smoke test asserts the labels.

## 2026-12-17: several files at once, in tabs

What: `viewmodel.preview_texts_change` (and `files_with_text`, `texts_of_files`), `files_dialog.py`, `multi_text_dialog.py`, Edit → Edit text of several files….

Decided:
* *A menu item and a picker, not a multi-selection in the tree.* The tree's single selection drives the panes; a multi-selection would change what every pane means. A picker with ticks is plain, shows file sizes, and starts with the file of the selected row.
* *One plan.* The tabs' texts are written to temporary files and given to `make_text_plan` together, so the checks, preview, backup, check after writing and Undo are one operation. A refusal names the tab (*your text of Map020.json*).
* *Whole files only.* A tab is a whole file (the same text as Edit text of this file), because that is what the text plan checks against the project's own base line.
* *Typed text survives a refused preview:* the tabs come back with what was typed, not the printed text.

Left out (next PR): handing several files to the person's own editor (several scratch files in one folder, the program started with all of them), a find box inside the tabs.

Checked here: two files in one preview/apply/Undo (byte for byte), a mistake in one tab, the flow with stand-in dialogs. Not checked here: the real dialogs; the smoke test has a step.
* *Dialogs are given back to Qt* (`MainWindow._dispose` calls `deleteLater` after the answer was read): closing a dialog only hides it, and as a child of the window it would keep its texts for good (found in review). The tabs also show their dot when they come back with typed text, and the smoke step is skipped for a project with fewer than two event files.

## 2026-12-17: several files in the person's own editor

What: `external_editor.MultiSession`, `command(editor, *paths)`, the same banner and Stop as for one text in `multi_text_dialog.py`.

Decided:
* *One folder, one scratch file per tab, one program started with all of them.* Programs that open several files as tabs (Visual Studio Code, Notepad++) work as the person expects; Notepad shows only the first, which the guide says. No project-wide scripting of the person's program.
* *A bad file does not hide a good one.* `poll()` returns the texts that could be read together with a sentence naming the file that could not (UTF-8 is required, as for one text); a save is never lost because of its neighbour, and the bad file is looked at again at its next save.
* *The rules of one text are kept:* the tabs are read-only while the program has the files, a final read before the session ends, a question when the last save cannot be read, the scratch folder removed, and the check that the temporary folder is not inside the game.

Left out: a find box inside the built-in tabs (next), opening the files in a program that is not started by path.

Checked here: `MultiSession` (files, saves, a bad file named, failed write leaves no folder, the command line); the window with stand-in dialogs. Not checked here: the dialog with a real program; the smoke test runs the session with a stand-in launcher and real scratch files.

Follow-up (same day, review of the pull request): scratch names that come out the same after shortening (for example two maps whose digits are not 0-9) get `-2`, `-3`… so one file never overwrites another; and when several saves cannot be read as UTF-8, the message names all of them, because dropping the session discards them together.

Follow-up (editor support, review of the pull request): the text lines of the VS Code grammar use the scope `meta.text-line.rpgsa` so that a theme does not colour them as strings (a change made by hand on the branch). To keep the editing behaviour of a string (no closing quote typed inside `|text|`), the extension's `tokenTypes` maps that scope to the string token type, which changes editing only and no colour.

## 2026-12-18: find and replace across the project works on the printed text

**What.** Edit → Find and replace in the whole project… prints every file with `print_file`, looks for the word in the text lines (`|...|`; optionally in every command line), lists the places with a tick each, and hands the changed texts to `preview_texts_change`. It is the fourth scope of "edit several at once" and adds no writer.

**Why.** The text plan already parses, checks the base fingerprint, matches by file, event and page, previews and applies several files as one change with one backup and one Undo. A replacement that goes through it gets all of that for free, and a replacement that breaks a command is refused with the line named, instead of being written. No second way of changing a project was added ("nothing writes to a game project except `apply`").

**Choices.** The needle is escaped (no patterns), and the replacement is taken literally, because message codes are full of backslashes and brackets. The default scope is the text lines; the other lines of a command (names, speakers, choices) are opt-in; headings that name a file, event, common event, troop or page, the header and `#` lines are never searched. A replacement with a line break is refused. When more than 5000 places match, the list stops and replacing is disabled, because a ticked list must be the whole list. The search runs on a Find button, not on every key, because a big project's text is large.

**Left out.** Regular expressions; searching in the JSON of files that have no commands (names of items, actors, the database); a command line version; jumping from a listed place to its row in the tree. Checked here: `textsearch` and the flow through the window with stand-ins, and the real Qt dialog in the smoke test (offscreen). Not checked here: a real game with thousands of places.

Follow-up (review of the pull request): the list belongs to the search that made it. Changing the word or an option after Find disables Preview until Find runs again, and the request is built from the criteria of the search that made the list (only the replacement text is read from the box), so a ticked list cannot be applied to other matches or get around the 5000 limit. Whole word now holds at both ends whatever the first and last character of the word. Files whose text would not change (the replacement equals the text) are not counted as changes.

## 2026-12-18: the find-and-replace preview starts with a summary

**What.** `viewmodel.replace_summary` puts three lines above the plan's preview: what was asked (word, replacement, options), the ticked places by file, how many command lists would really change, taken from the checked plan (a place whose text already equals the replacement does not change its list, and neither does a spacing change that the parser ignores, for example a space added before a command; only the plan knows), and a reminder that the diff shows context. **Why.** The diff collapses unchanged lines and can show `...`, so the person could not check the count of changes against what they ticked (review of the previous pull request). **Left out.** Mapping each ticked place to its list: the number of places and the number of lists are shown side by side instead, and the person compares them.

## 2026-12-19: long lists of files are shortened in sentences, in full one click away

**What.** `viewmodel.short_files` writes at most three file names and "and N more" (nothing is shortened up to four names, because "and 1 more" would say no more than the name). The backups details, the *What* column, the message after Apply and the find-and-replace summary use it; the backups dialog gets **Show the files…** (a `NameListDialog`) for changes of more than four files. **Why.** A change of 102 files wrote 102 names into one paragraph (a screenshot of the previous find and replace), which hid the answer to "which files?" in a wall of text. **Left out.** Sorting by something other than name, and a list of files in the preview (the preview already has a heading per changed list).

## 2026-12-19: "Show in the tree" closes the find-and-replace window and the search comes back

**What.** Double-clicking a found place (or **Show in the tree**) closes the dialog, selects the place's page (or common event) in the tree through `viewmodel.locate_place`, and the window keeps the search (`_last_search`: word, options, unticked places) so that the next opening shows it again; the printed texts are kept for the same reading of the project. **Why.** The dialog is modal, because the preview and Apply that follow it must not run next to an open search; keeping it open beside the tree would have meant a second flow for the same writes. Closing and restoring gives the same use (look, then come back) with the flow that was already tested. **Left out.** Selecting the command of the place (the page is selected, and the text pane shows its commands); a non-modal dialog; keeping the search across a reading of the project, because the places may have moved.

Follow-up (review of the pull request): the kept search is what the controls say when the window closes, not the search that made the list; unticked keys belong to that list and are dropped when the word or an option differs. An empty word clears the kept search. A failed Apply reads the project again and ends the find-and-replace flow, since its texts and keys belong to the reading before. A match carries `owner_slot` and `page_slot` (the position of its row among the file's rows and of its page among that row's pages: the tree merges owners with the same number and name into one row and lists their pages one after another) so that `locate_place` picks the right one, and checks the slot against the numbers so that a tree that no longer fits gives "not there" and never another place, and showing a place clears the tree filter when it hides the place.

## 2026-12-19: a find box in the editors, built on the same matcher

**What.** Ctrl + F opens a find bar (`find_bar.FindBar`) under the text of the page editor and of the tabs of several files. It selects the next or previous place (wrapping) and counts them; it never edits. The matching is `textsearch.occurrences` and `textsearch.step`, so "Match case" and "Whole word" mean the same as in the project-wide search (the needle is escaped, whole word is checked at both ends).

**Why.** Looking for a word in the text being edited should not need a trip through the project-wide search, which skips headings and `#` lines and works on the saved project, not on what was typed.

**Left out.** Replace inside the editor (the project-wide find and replace does it, checked and undoable), highlighting every place at once, and regular expressions (nothing in a typed word is a pattern, as everywhere else). The search is over the whole text of the editor, unlike the project-wide search, because it looks at what the person sees.

Follow-up (review of the pull request): Esc is a window-level shortcut that is on only while the bar is open (the box's own key handling missed the case where a button or the text had the focus, and Esc then reached the dialog's reject); the count is refreshed from the document's `contentsChanged` after 150 ms (`textsearch.position`: where the selection stands, going nowhere), and the bar disconnects the document of the tab it leaves.

Second follow-up: the same delayed recount also runs when the cursor or the selection changes, so "3 of 5" does not stay on screen after the person clicks away from the place (`FindBar._signals` are connected in `set_edit` and disconnected when the tab changes).

## 2026-12-19: Undo and backups are one menu entry

**What.** The Edit menu had **Undo last change…** (the first thing built) and **Backups of this project…** (a list that can put back any change). They are now one entry, **Undo and backups…**, after a separator under the editing tools. It opens the list with the last change Undo would take selected (`BackupsDialog`: the newest row with `undoable`, a field of `BackupRow`), so undoing the last change is: open, press **Put back this change…**, confirm. `MainWindow.undo_change` is gone; `show_backups` became `undo_and_backups`. Sentences that named the old entries (the preview, the apply message, the empty-window help) say "Edit > Undo and backups".

**Why.** Two entries did nearly the same job with different words, and the list could do everything Undo could, with the reason shown when a change cannot be put back (Undo only said no after being asked).

**Left out.** A second button "Undo the last change" in the list (the selected row already is that), and a shortcut (it writes to the project). `viewmodel.last_change` stays, tested, as the answer to "what would Undo pick"; the window no longer calls it, because "the newest row that can be put back" is what the list shows.

Follow-up (review of the pull request): the first version selected the newest row that *can* be put back, which could skip a blocked newer change and offer an older one, a different default from the old Undo (which refused and said why). The selection is now the newest `undoable` row, blocked or not; when it is blocked its button is off and the reason is shown, and the confirmation still names the change. Nothing is ever chosen for the person beyond what the old Undo would have taken.

## 2026-12-19: map names from MapInfos.json, shown only

**What.** `project.map_names` reads `MapInfos.json` (the editor's list of maps) and the window shows, on the row of each map file, its name and the path of names down from the top map (`Campus › Campus_Night`). The tree search matches this text, so a map is found by its name or by the name of a map above it; the picker of several files shows it as well. `MapName` keeps the name, the path, `parentId` and `order`.

**Why.** `Map028.json` says nothing about the map; the game's own names and tree are in `MapInfos.json` and are what a person remembers.

**Left out.** (1) Writing to `MapInfos.json` (renaming a map, moving it): that is a change to a game file, so it would go through `apply` with its own plan, signature check and backup, in a later pull request. (2) A tree arranged like the editor's map tree (the rows stay sorted by file name). (3) `expanded`, `scrollX`, `scrollY` (the editor's own view state, not read; `order` is the map's place in the editor's list and is kept but not shown). (4) Anything that depends on the file in a plan: it is not in a snapshot's signatures, because nothing is written from it.

Added in the same pull request (on the author's request): the Properties box of a map file also says its map name and path, its parent map as a file name (`Map019.json (Campus)`, or "none (a top-level map)", or "not listed in MapInfos.json") and the maps inside it in the editor's `order` (`viewmodel.map_properties`). A click-to-jump from the parent line is left for a later pull request.

## 2026-12-19: the tree search runs on Enter or a button; Collapse all

**What.** The box above the tree no longer filters at every letter: Enter, or the new Search button, runs `_filter_tree`; an emptied box (backspacing, or the box's × button) still shows every row at once (`_search_typed`). **View → Collapse all rows of the tree** closes every open row, row by row, leaving the selection and the search box alone.

**Why.** On a project of this size one letter ("p") matches half the tree, opens it and costs time on a slow disk; and after a search the opened rows stayed open, each to be closed by hand.

**Left out.** Closing the rows a search opened automatically when the box is emptied (the person may have opened some of them on purpose), an Expand all (a thousand events, each read when opened), and a keyboard shortcut. Two details worth knowing: `QTreeView.collapseAll` only reaches rows that were laid out, so the collapse walks the items; and scrolling to the selected row would reopen its rows, so it does not scroll.

Follow-up (review of the pull request): after Apply or Undo the tree is filtered again by the word that was *searched* (`MainWindow._applied_search`, set by `_filter_tree`), not by whatever is in the box, which may be a word typed after the last search and never submitted; the box still gets its text back. The smoke test now checks Enter and the Search button each on their own, closes two levels of rows with a selected row, and gives the next steps the rows they use (`_place` / `_restore_place`).

## 2026-12-20: rows for maps without events

**What.** `viewmodel.with_map_rows` adds to the window's tree a row for every map that `MapInfos.json` lists and that has no row of its own: a file with no events (often a map that only serves as a folder for other maps, the top of a branch in the editor's tree), or a file that is not in the data folder. Kind `map without events`; summary "no events, a folder for N maps", "no events" or "not in the data folder"; the Properties box adds the usual map lines and a note. A file that could not be read gets no row (its problem is already told).

**Why.** The parent of a branch was missing from the tree, so a person following the map names (`Campus › Campus_Night`) could not find the map at the top of the path.

**How it stays safe.** A different kind, so nothing that works on files treats it as one: there is no text to edit (`text_to_edit` gives None), the picker of several files and find and replace look only at `explore.FILE` rows, and `Loaded.empty` ignores these rows (a project with no events at all still shows the help text). The rows are made in the window layer; the core `build_tree` and the command line are unchanged.

**Left out.** Showing the folder maps as a real tree (children under their parent), and anything that writes.

Follow-up (review of the pull request): "no events" is said only when the map's own `events` list is empty (`viewmodel.has_events`; `viewmodel.events_of` tells three states: an empty `events` list is "none"; a list with an event, or one not shaped like a map's, is "some"; a file with no `events` list at all (missing or null) or not a map's shape is "unknown", with its own wording, "no list of events in the file"), because a map whose events all have unreadable lists also has no row of its own: it says "events, but no commands to show", and its read problem stays reported. The count of maps under each map is made once (`Counter` of the parent ids), not by a scan for every row, which was quadratic in the number of listed maps.

## 2026-12-20: `viewmodel.py` becomes the package `viewmodel/` (a pure move)

**What.** The 770-line `rpg_story_window/viewmodel.py` is now a package of the same name: `tree.py`, `usage.py`, `change.py`, `texts.py`, `backups.py` and `outcome.py` (what the others share), and `__init__.py`, which only re-exports the names. `viewmodel.load`, `viewmodel.preview_change` and every other name work as before, so `window.py` and the dialogs did not change. No behaviour changed: every function and class has the same syntax tree as before the move (checked by comparing them), and the unit tests and the smoke test pass as they were.

**Why.** One file held seven jobs (the tree, uses of a number, changing a number, editing text, find and replace, backups, Undo). A review of one of them meant reading all of them, and the reviews of the map rows kept finding small edge cases in a file that was too long to see whole. One reason to change per file (CONVENTIONS).

**How it stays safe.** The parts form a line, not a circle: `outcome` imports nothing of the package, `tree` only `outcome`, and `usage`, `change`, `texts` and `backups` import from `tree` and `outcome`. Moving `Outcome` and `short_files` to `outcome.py` was the one choice that was not just cutting along the old section banners: `change` and `backups` each used a name of the other.

**Left out.** Any change of behaviour, and the same split for `window.py` and `smoke_test_qt.py` (separate pull requests). Three tests that reached a name through the old module now say where it lives: `viewmodel.texts.print_file` and `viewmodel.change.apply_plan` (patched where they are used), and `textsearch` and `explore.Node` imported from the core instead of through `viewmodel`.

## 2026-12-20: `window.py` is split into mixin classes (a pure move)

**What.** The 880-line `MainWindow` keeps `__init__` and the helpers for jobs and dialogs in `window.py` and inherits the rest from four classes, one file each: `TreeMixin` (`window_tree.py`), `EditingMixin` (`window_editing.py`), `LookMixin` (`window_look.py`) and `SearchMixin` (`window_search.py`). `from rpg_story_window.window import MainWindow` is unchanged, and so is every method name. No behaviour changed: every method, and the class attribute `_applied_search`, has the same syntax tree as before the move (compared), and the unit tests and the smoke test pass as they were.

**Why.** The same as for `viewmodel` (previous entry): one file with every job of the window is slow to review, and the reviews kept finding small edge cases in it.

**Why mixins.** The methods share the window's state through `self` (the tree, the boxes, `loaded`). Mixins move them without changing a call, a test double or a signal connection; separate objects would have had to be passed the window and would have changed every call. The price: a part cannot be read without knowing that `self` is the whole window, which the first line of each file says. A next step could turn the parts that need few attributes into plain helpers, as its own change.

**Left out.** Any change of behaviour, and `smoke_test_qt.py` (its own pull request). The tests that put a fake dialog in place now do it where the dialog is opened (`window_editing.ChangeDialog`, `BackupsDialog`, `FilesDialog`, `SearchDialog`; `window_tree.ProjectError`), and the stand-in for PySide6 forgets the new files like the others. A mixin that was missed would show as a missing method in the 914 tests, not as a silent difference.

## 2026-12-21: `smoke_test_qt.py` is split into steps (a pure move)

**What.** `main()` was one function of 980 lines with 24 steps in it. The steps are now 22 functions `step(ctx)` in four files of `rpg_story_window/smoke_steps/` (`opening`, `changing`, `editors`, `project`); the first two steps (import PySide6, create the window) stay in `smoke_test_qt.py` because they create what the others use. The command, `python -m rpg_story_window.smoke_test_qt`, its options and its output are the same.

**Why.** The same reasons as for `viewmodel` and `window`: a file of 1050 lines is slow to read and review. The steps did not pass anything to each other except the window and a few values, so they could be cut apart; those values now live in one `Context` object (`harness.py`) instead of local variables of `main`.

**How it was checked.** Every `with step(...)` block has the same syntax tree as before (compared, all 24), and so have the helpers. The offscreen run gives 24 passed, and a run with `--project` on a copy of the test project prints the same steps and results as before the move. The steps that need the test project (those that write, then Undo) are still skipped with `--project`, as before.

**Left out.** Any change of a check, and any other test file. A step that fails still lets the next ones run. Two failure paths are kept as they were (a review found both): if the window cannot be made, `win` stays `None` and every step fails and is reported by itself, instead of the run stopping; and the first snapshot of the files is taken after the probe of a folder that is no project, so a file that cannot be read does not hide the probe's line.

## 2026-12-21: the story lint, first four rules

**What.** A read-only `lint` command (`lint.py`) with four rules: `picture-never-erased`, `pictures-partly-erased`, `autorun-never-ends` and `switch-left-on`. It reports places to look at and ends every report with what it could not look at (plugin commands, picture numbers computed in scripts).

**Why these four.** They are what the author's own game showed: portraits left on the screen after a battle (a "delete all pictures" list one number short, and pictures never erased) and a softlock in a scene whose switch only a stricter page turns off. They use only standard commands, which the tool already reads; no plugin knowledge is needed.

**Decisions.**
* *Not part of the core data path.* A new module that reads records and page conditions. The command table, parser and `apply` are untouched, and nothing in a project is written.
* *Findings, not verdicts.* A game may leave a picture on screen on purpose. Each message says what was found and why it may matter; none says "bug".
* *Two levels for pictures.* "Never erased anywhere in the project" is general but also lists pictures meant to stay; "shown and partly erased in one list" is rarer and points at a cleanup list that is too short. Both are kept, in separate rules, so the second is not drowned by the first. A common event called by a list counts as erasing what it erases (each worked out once, so that a common event that calls itself ends).
* *A sequence is not a gap.* In `switch-left-on`, a page that sets the later page's conditions itself (a constant written to the variable, the switch turned on, the self switch set) is a staged sequence and is not reported. A page that writes the variable from another variable is reported, with a sentence saying so: this is the real case, where the value decides.
* *An empty autorun page is never started by the engine* (a list that has only the end marker); a first run on a real map reported one, so the rule skips it and a test says why.

**Left out.** A jump to a label that does not exist (the engine just continues), loops with no exit, showing findings in the window, rules that read a per-game file (they belong with the plugin schemas: the file that says which plugin command shows or erases something). Following a page that another page starts.

**Honest limit.** Checked here on three real maps from the author's game and on invented projects, not on the whole game. The window and a run on the whole game are for the author to try.

**Follow-up, the same day: the first run on the whole game.** The author ran `lint` on all 23,762 command lists: 118 `pictures-partly-erased`, 112 `autorun-never-ends`, 19 `switch-left-on`, no `picture-never-erased`. Too many to read, so the rules were narrowed before they were trusted:
* `pictures-partly-erased` now needs the list to **end with an erase** and to leave **no more pictures than it erases**. The 118 were mostly "show the GUI" lists (they show many pictures and erase a few while replacing them); the real case (a cleanup that is one short) still matches.
* `autorun-never-ends` now counts what the page can reach: the common events it calls (each once, transitively) and scripts that write switches, variables or self switches. A page with plugin commands says how many, since one may end it. How many of the 112 this removes is not known here: the game's data was not available, so the author is asked for one or two of the remaining pages.
* Findings with the same message are shown once with their places: the 19 `switch-left-on` are one template copied into 19 maps (the same switch and variable), so they are one cause.

**Follow-up, review of the pull request.** Valid findings, all fixed with a test each:
* *Walking the common events.* The recursive walk could overflow the stack on a long chain of calls and repeated work on a common event reached by many paths (two calls at each of 16 levels took 0.17 s and four times more for every two levels). Replaced by `_Reach`: an explicit stack and a visited set, once per list; the same walk now also feeds the autorun rules.
* *`erasePicture(²)`*: `str.isdigit()` accepts characters that `int()` rejects; only ASCII digits are read as a number, anything else is "worked out when the game runs".
* *Self switch and Erase Event do nothing in a common event that the game starts by itself* (it has no event, so the engine ignores event 0; a common event called by a map page inherits the caller's event and does count), and on a map page a self-switch write ends the page only when it turns the page's own self switch off (later rounds made this exact; the hand-over rule covers the later page's letter). An unconditional page that only sets a self switch is now reported.
* *An empty autorun common event is started by the engine*, unlike an empty map page: only map pages are exempt.
* *Later writes win.* `switch-left-on` reads a page's writes in order: `Set variable 97 = 2` followed by `97 = variable 2715` is "computed", and a switch turned on and then off is not "set".
* *A lower threshold is not stricter.* A later page that needs variable 97 at least 1 does not add a condition to a page that needs at least 2.
* `--file` with a name that is not in the project is an error that says what to do, not an empty report; the whole project is still analysed so that common events are followed.

**Follow-up, the second run on the whole game.** The author printed three of the remaining `autorun-never-ends` pages. Two of them (a scene step that ends with `set switch 147 = ON`, and an initialisation page that ends with two switches turned on) look like one pattern (the later pages of those events were not printed, so this is read from the page text, not proven): MZ runs the last page of an event whose conditions hold, so a page that makes a *later* page's conditions true hands the event over and stops. The rule now counts that as an end (`_hands_over`): every condition of a later page that this page does not already have must be something the page can make true (Control Switches ON for that switch, a Control Variables range that includes the variable, Change Party Member for an actor condition, Change Items for an item condition, a self-switch write, or a script that writes state). An earlier page is never a target, a switch turned off is not a hand-over, and a later page with one condition the page cannot make true is not either. The third page (no condition, text and party changes, no switch) was not shown with its neighbours; it is likely the same pattern through an actor condition, which is covered. A console that wraps at column 120 had also removed single spaces from the pasted output ("listis"); redirecting to a file shows the text is right. The second run left 9 pages, all with no condition. Three of them were pages 1 to 3 of one event, so earlier pages are shadowed by a later page with no condition (the engine runs the last page that holds): `_shadowed` skips an autorun page when a later page of the event needs nothing beyond what this page needs.

**Follow-up, second review round.** Fixed, with a test each: `--file` now places a picture that is never erased in the chosen file (`lint(..., only_file)`; the erase search stays project-wide); a condition value of another shape (a list or text where the editor writes a number) is left out instead of crashing; scripts count as writing state only when they call `setValue`, `erase`/`eraseEvent` or touch `_data`, so `$gameSwitches.value(9)` no longer ends a page; a self-switch write ends a page only when it turns the page's own letter OFF (a later page's letter turned ON is the hand-over rule); and `switch-left-on` treats a write inside a branch, loop or choice, or one made by a called common event, as uncertain, because the order of those writes against the caller's is not kept. The last two make the rule report more, never less.

**Follow-up, the third run on the whole game.** Two new findings after the script rule was narrowed were dispatcher pages (`$gameMap.event(65).start();` and nothing else): the old rule let any `$gameMap.event` script end a page, the new one correctly stopped doing that, and the dispatchers showed. The rule now follows a literal `$gameMap.event(N).start()` to event N of the same map (all its pages, with the common events they call) and counts what it does to the page's condition, except Erase Event and Self Switch, which act on that event. A started event that is not there is ignored, and the message says which events were looked at. Two single-page events with trigger autorun and no condition and nothing to end them (confirmed by the trigger of each page) are left reported: they are real, and may sit on maps the game never enters.

**Follow-up, third review round.** Five valid comments, fixed with a test each: numbers read from scripts are at most nine digits (a 5000-digit text made `int()` fail; a longer number is "worked out when the game runs"); a hand-over needs an effect that can reach the later page's condition (a constant below the threshold, an addition of nothing, a subtraction, another actor or item, a removal or a decrease do not count; a value from a variable may); a page is overridden by a later page whose variable threshold is as low or lower (`_implied`, shared with the hand-over check); an uncertain OFF turns a sure ON into "computes" for switches and self switches, and a later sure ON restores it; and the limit note (and the guide) now say which started events are followed. The size of `lint.py` (about 650 lines) is noted: splitting it into a package is a pure move for its own pull request, after this one.

**Follow-up, fourth review round.** Six valid comments, fixed with a test each: a started event's pages that a later page always overrides are left out (their cleanup cannot run); every page of a map event is kept as a possible later page, whatever its trigger, so a cleanup page with the action trigger is seen (only a page that runs by itself is reported); `_turns_off` and `_makes_true` read the writes in order, so an OFF followed by an ON is not cleanup and an ON followed by an OFF is not a hand-over (an OFF inside a started event still counts, since that event runs on its own schedule); a Control Variables command ends a page only when it can take the page's own variable below its threshold (`Set variable 3 = 1` for "at least 1" does not); and the wording about Erase Event and Self Switch in common events is qualified.

**Follow-up, fifth review round (ten comments).** Fixed, with a test each: `--file` for a file that exists but could not be read now says so (and what to do), and `--file ""` is an error, not "no file"; a call in a comment or inside a string (`// erasePicture(3)`, `"…erasePicture(3)…"`) is no longer an erase, nor a state write or a started event (`_script_text`); a literal script erase counts in the cleanup-tail check; writes are read in order for every condition, not only switches (`_final`): an enabling write that a later write that always runs undoes (variable set to 3 then 0, actor added then removed, self switch off then on, variable below the threshold and back) does not make a hand-over, and does not end a page; a write counts as "always runs" only when it is outside branches and loops and not after Exit Event Processing, Jump to Label or Break Loop (`_sure_ids`); and shadowed pages are left out of both sides of `switch-left-on`.

*Left as known limits, said in the guide:* (1) a hand-over credits each missing condition on its own, so two conditions that are only made true on different branches of the same page are both credited (path-sensitive analysis is a heavy lift for a "look here" tool); (2) the pages of a started event all count as possible cleanup, though the page that is active when it starts depends on switches that are not known here, so a finding can be hidden. About the started event getting its turn: the engine's map update runs the interpreter first and sets up any event flagged as starting in the same step, before the events update and flag the autorun page again, so a started event is run before the dispatcher repeats (read from the engine's update order, not run here; the author's game agrees, since a dispatcher page there works).

## 2026-12-22: `lint.py` becomes the package `lint/` (a pure move)

**What.** The 730-line `lint.py` was split into `rpg_story_adjuster/lint/`: `report`, `codes`, `scripts`, `pictures`, `pages`, `effects`, `autorun`, `leftover`, and `__init__` with `lint()`. Nothing else changed.

**Why.** One reason to change per file (CONVENTIONS): the file held the report, the script reading, two families of rules and the page model, and five review rounds had each touched a different corner of it. A split in its own pull request keeps the review of behaviour apart from the review of a move.

**How it was checked.** Every function, class and constant (68 names) was compared by its syntax tree with the old file: none differs, none is missing, none was added except `__all__`. The existing 1,006 tests pass unchanged, and `tests/test_lint.py` was not touched (it only uses `lint`, `render` and `LintReport`, which `rpg_story_adjuster.lint` still exports). Imports were checked for names that are missing or unused. The private names (`_Page`, `_final` and the rest) now live in their modules and are imported across modules; they are private to the package, not to a single file.

**Left out.** `tests/test_lint.py` stays one file (mirroring the package in `tests/` can be its own pull request); no rule changed.

## 2026-12-23: `forms.py` becomes the package `forms/` (a pure move)

**What.** The 768-line `forms.py` was split into `rpg_story_adjuster/forms/` by family of commands: `state`, `conditions`, `messages`, `declared`, `changes`, `simple`, with `common`, `scan` and `registry` (the table `say` and `unsay` go through). `forms/__init__.py` exports the public names and the private tables that `editorwords` and the tests read, so no caller changed.

**Why.** One reason to change per file. The file was already sectioned by command family; a new command now means one small module, not a 770-line file.

**How it was checked.** All 78 names (functions, classes, constants and tables) compared by syntax tree with the old file: none differs, none is missing, only `__all__` is new. Three small tables moved to the module that needs them first (`_ON_OFF` to `common`, `_BOOLS` to `scan`) so that no import cycle is needed; their definitions are unchanged. Names checked for missing or unused imports. The existing tests pass unchanged and `make_editor_support.py --check` shows the editor files are unchanged.

**Left out.** `tests/test_forms.py` stays one file. The next candidates are `apply.py` and the file-level part of `parser.py`, each in its own pull request.

## 2026-12-23: the console `print` says when a page starts

**What.** `printer.print_file(..., describe=True)` adds a `# starts: ...` comment under each map event page (trigger and conditions) and each common event. Only `print_one`, the console path of `print`, asks for it. `pagewords.py` writes the sentence.

**Why.** Reading a lint finding (an autorun page that never ends, a switch left on) needs the page's trigger and conditions, and they were not in the text, so the person had to open the editor or dig in the JSON.

**Why a comment, and why not in saved text.** The parser already ignores `#` lines, so even text saved from the console reads back the same (tested). The files from `print --out`, the window's text and the text used for the "text is old" check are unchanged: the default is off, so no golden file, checksum or editor round trip moved. A wording or format of the line can therefore change later without touching a data format.

**Left out.** Troop pages (their conditions are about battle turns, not story switches). The window does not show the line yet.


**Follow-up (review of the pull request).** A self switch letter is said only when it is one printable character, so a strange value in a file can never put a second line into the comment (the parser would read that line as syntax). The test of `print --out` now also fails when no file was written.

**Second follow-up.** A common event whose trigger is not 0, 1 or 2 gets no line (the tool does not know it). Trigger 0 says "when called by an event, item or skill", because items and skills can run a common event too.

**Third follow-up.** A condition that is ticked but cannot be read (or `conditions` that is not an object) is said as "a condition this tool cannot show", never dropped, so "no condition" means there really is none. An autorun or parallel common event with no usable switch says "but no switch is chosen" (the engine reads switch 0 as off, so such an event does not start).

**Fourth follow-up.** A condition flag that is not a boolean (`1`, `"true"`) is a condition the tool cannot show, not an absent one: the engine may read it as ticked. Only `false` or a missing flag means "not ticked".

## 2026-12-23: lint rule `music-not-restored`

**What.** A list with Save BGM (243), then Play BGM (241) or Fadeout BGM (242) after it, and no Replay BGM (244) after the save (in the list, or in a common event it calls, found with the same `_Reach` as the picture rules) is a finding.

**Why.** It was the first thing the user asked the lint for: music that does not come back after a scene.

**What it does not judge, on purpose.** (1) A list that leaves the scene after the change (Transfer Player, Game Over, Return to Title): a map or screen has its own music, and scenes that end by moving the player are the common case. (2) A list with a script line after the save that mentions `bgm`: it may replay the music; a script is never read for meaning. (3) A save without a change, or a change without a save: harmless, or restored by another event. (4) Save, change and replay in different events (a scene split in two pages or events): the rule looks at one list and the common events it calls. Plugin commands after the save are counted in the message, as in `autorun-never-ends`.

**Known limit.** Order is flat: a Replay BGM inside one branch of a Conditional Branch counts for the whole list. The same simplification as the picture rules.

**Not verified.** The rule was tested only on invented lists with MZ's real parameter shapes; how many findings the user's whole game gives, and whether they are real, is not known until he runs it.

**First run on the user's whole game (2026-12-23).** 4 findings in 23,762 lists: one is the start half of a fight helper whose end half (a different common event) replays the music, a false alarm of exactly the kind (4) above; three are one training scene (two maps and a test event) that saves the music, fades it out, and reaches no Replay BGM through any common event it calls, so a real candidate (to be confirmed by listening in the game). The old rules gave the same results as before. A rule that follows a save to a replay in another list was considered and left out: it would have to follow every route the game can take, for one finding in the whole game.


**Review of the pull request: running order.** The first version read "what can run after the save" from `_Reach`, which lists the common events after all the list's own commands, wherever the call is. That let a replay in a helper called *before* the save count, and a replay before the change count, and it stopped at the first save of a list. The rule now follows the commands in the order they run, with each called common event put in at the place of the call (`_Events` in `lint/music.py`, without recursion, one result per list): a Save BGM of the list itself opens an episode, a Play or Fadeout BGM after it changes the music, a Replay BGM after the change closes it, and a second save starts a new episode. A scene exit (Transfer Player, Game Over, Return to Title) in a called common event after the change counts like one in the list. A change inside a called common event is found and said so. A chain of calls that grows past 5000 relevant commands is cut and gets no verdict (one list in a game would never be that long). A Save BGM inside a called common event does not open an episode for the caller: that common event is judged as its own list.

**Second review round.** (1) Common events that call each other in a ring made the walk exponential, because a result cut by the loop was not kept and so was worked out again at every call. A loop is now cut once and marked "unknown" at the place of the call (a list that is still open there is not judged) and every result is kept, so the work is the size of the project however the calls are nested; this replaces the cap-only protection, which stays for very long results. (2) A second Save BGM no longer erases an unfinished episode: a list that was changed and not restored when the next save comes is reported, and a later replay does not clear that earlier failure.

**Third review round.** (1) The size limit also applies to the list's own commands, not only to those that come from called lists. (2) A Save BGM inside a called common event overwrites the single saved-music slot, so an episode that was already changed is lost (kept as pending), whatever replay follows. (3) Pending episodes stay pending to the end of the list: a scene exit after the change or a script that mentions the music ends the verdict for all of them, and a replay closes only the current episode. Plugin commands are counted for every pending episode from its own save on. These are the same kind of case as the earlier rounds (odd sequences inside one list); none changes what the rule says about a list with one save and one change.

**First run on the whole game, after the review rounds.** The three findings of the breathing-training scene disappeared once a scene exit in a called common event counted. The common event it calls inside its loop has two Transfer Player commands, but both inside a branch (the way out when the player passes out), so the path where the player wins still ends on the map without the music. A scene exit therefore now excuses an episode only if every path takes it: not inside a branch of its own list, and not in a common event that is called from inside a branch. The price: a list whose `if` and `else` both transfer is reported (a place to look at, not a bug). The same rule applies to the pending episodes.

## 2026-12-24: the `plugins` command lists plugin commands before any is interpreted

**What.** `plugins` counts plugin commands (357: plugin, command, text, arguments; 356: old style, one line) and prints them by use with their argument names; `--plugin NAME` adds a real example of the arguments and the first three places. Read-only, from the records, no knowledge of any plugin.

**Why.** The lint cannot read 8,582 plugin commands in the user's game, and the music and picture rules have to hedge because of it. Writing a "plugin schema" (what a command does to pictures, switches, music) needs the real command names and real argument shapes of the game first; guessing them from the plugin's name is the failure this project guards against (the command table must agree with the engine, not with the code). The list is the input of that design, and it is useful on its own.

**Left out.** Reading `js/plugins/*.js` (not part of the data folder; the user sends the comment block or the command he asks about). Any effect on the lint rules. A per-file filter.

## 2026-12-24: the plugin list (`js/plugins.js`) is read, and a plugin that is not loaded is a finding

**What.** `pluginlist.py` reads `js/plugins.js` (beside the data folder) as data: `{name: switched on}`; a `status` that is not exactly `true` is off. `lint` gets it as an optional argument and has a sixth rule, `plugin-not-installed`; `plugins` shows a status per plugin (`on`, `OFF`, `MISSING`).

**Why.** The user's game calls two plugins that are not installed (one renamed, one never added): five commands that do nothing. Unlike the other rules this is not a guess: the engine runs a plugin command only if the plugin is loaded, and `plugins.js` says which are. It was found by reading the real `plugins.js`, not from the data folder alone.

**Where the file comes from.** The folder next to the data folder (`../js/plugins.js`): the same place for the editor project and the deployed game. If it is missing or not a plugin list, the rule says nothing and the report says that plugin commands were not looked for. The lint function stays pure: it receives the list, and the reading is in the command line.

**Limits.** The name is compared exactly (it is how the engine finds the command). The rule cannot know whether the command name exists in an installed plugin (that needs the plugin's code or comment block), nor a plugin that loads under another name than its file.

**Left out.** Using the list to say that a plugin's commands are harmless (the per-project plugin effects file): it needs the plugin's own documentation, so it comes in its own design pull request.

**Review of the pull request.** (1) The plugin list is the value assigned to `$plugins`, decoded from the first non-blank character after `=`, and it must be a list; before, a `[` nested in another value of the file could be read as the list, and a plugin list that fails to decode through too deep a nesting (`RecursionError`) now counts as "not a plugin list", like any damaged file. (2) The `plugins` table keeps the plugin's real name apart from its shown (possibly cut) name, and the status is asked for the real name; `--plugin` accepts either. (3) The guide says the rule is about MZ commands only (an old-style command names no plugin) and that it is a mismatch between the event and the plugin list, not proof: a plugin may register its commands under a name that is not its file name.

**Second review of the pull request.** (1) `parse_plugin_list` takes the `$plugins = ...` that starts a line and is not inside a block comment, and the list must end the statement (`;`, a comment or the end of the text): `// $plugins = []` above the real line, or `[] + x`, no longer give an empty list. Candidates that fail are skipped; none left means None. (2) A plugin named in several entries is on when any entry is on (the engine loads it from the first one that is). (3) An empty plugin name is kept as `""` for the status lookup; "(empty)" is only the shown text. (4) `plugins --plugin NAME` prefers an exact event name over a shown name. (5) `lint` reuses the data folder found at the start. (6) The user guide, the changelog and the lint example say that `MISSING` is not proof when a plugin registers commands under a name that is not its file name.

## 2026-12-24: a design for the plugin effects file (nothing built)

**What.** `docs/technical/plugin-effects.md` proposes a person-written JSON file (`--plugin-effects FILE`, a closed `touches` vocabulary, unknown unless declared) that makes the plugin hedges of the lint rules accurate, a `plugins --template` option to start one, and four pull requests to build it.

**Why.** The report says 8,582 plugin commands were "not read", but they are 22 kinds, and most cannot touch what the rules look at. Designing first, because the format would be a promise.

**Honest limit.** No rule suppresses a finding on account of plugin commands today, so the file changes the hedge text and the "Not looked at" count, not what is reported. That is why the page asks the owner whether it is worth building before any code.

**Owner's answers (same day).** Worth building: yes. The file is found automatically in one fixed place (`rpgsa-plugin-effects.json` in the project folder), with `--plugin-effects` to override and `--no-plugin-effects` to switch off, and every run that uses one says which file. Vocabulary: the conservative path (closed list of six, an unknown word is an error, new words only with a new `schema_version`, `[]` claims only those six things).

**Left out.** Reading plugin code; a shared catalogue; per-argument rules; guessing from names; a search path or parent folders. automatic discovery of the file.

## 2026-12-24: the plugin effects reader (step 1 of the design)

**What.** `plugineffects.py`: `parse_plugin_effects` (pure) and `read_plugin_effects` (explicit file, or the fixed file in the project folder). No command uses it yet, so nothing a user sees has changed.

**Choices.** (1) Every problem with a found file is an `EffectsError` with a plain message; there is no path that turns a bad file into "harmless". (2) A name written twice in one object is refused (JSON would silently keep the last). (3) A named command with no `touches` is unknown and does not fall back to `"*"`: `"*"` means the commands that are not named. (4) `min_reader_version` decides whether the file is accepted, so a later version can stay readable by this reader; it defaults to `schema_version`. (5) A file over 5 MB is refused before it is read, and too deep a nesting is a plain error, not a crash. (6) Unknown fields are accepted and ignored (the tool never rewrites the person's file).

**Left out.** Finding the file from the command line and showing "read from <path>" (step 2); using the effects in the rules (step 3).

## 2026-12-24: `plugins` uses the plugin effects file (step 2 of the design)

**What.** `plugins` finds the file (`--plugin-effects`, else `rpgsa-plugin-effects.json` in the folder above `data`, `--no-plugin-effects` to skip), prints "Plugin effects: read from <path> (N commands declared)." first, adds a Touches column and, with `--plugin`, a touches line and the note. `--template FILE` writes a starting file.

**Choices.** (1) Only `plugins` has the options for now: on `lint` they would print "read from" for a file nothing uses, which would mislead; they arrive with step 3. (2) The effects are looked up by the command's real name, so `Kind` keeps it apart from the shown name, and two names that only look alike after cleaning stay two kinds. (3) `--template` refuses a path inside the project folder (resolved, so `..` and links do not get around it), never overwrites (`open(..., "x")`), does not create folders, and leaves out names that could not be read. (4) A broken or newer file stops the run (exit 2, nothing on stdout).

**Left out.** The rules using the effects (step 3); a `touches` column in the window.

