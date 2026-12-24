# Roadmap — RPG Story Adjuster

Phased plan. Each phase leaves the project usable and tested, and ends with exit criteria that are checked, not felt.  
**No write path is enabled until the corresponding dry-run and round-trip checks pass.** The design behind the phases is on [the pipeline page](docs/technical/pipeline.md).

---

## What this is

A command-line tool (Python, no dependencies in the core) for the event logic of RPG Maker MZ projects: find where a switch or variable is used, change IDs across a project with a proof that nothing was missed, and show events as readable text and turn edited text back into valid MZ data. It is for people who make games with RPG Maker MZ.

## What it is not

* Not a replacement for the RPG Maker MZ editor, and not a visual event editor.
* Not an asset tool: renaming, moving and finding unused files, and audio, stay in [rpg-asset-tools](https://github.com/volpison/rpg-asset-tools).
* Not a plugin-code tool: it never rewrites plugin JavaScript, and it handles plugin parameters and command arguments only when the plugin declares them as a switch or variable.
* Not a save-file migrator: save files made before an ID change keep the old ID (documented, not hidden).
* Not for MV or other engines: MZ first.

## Now

Done: the house skeleton; the command table (34 codes, written from MZ's own definitions and checked against the engine source and ten real maps); the span reader, the patcher with its proof and the safe file write; **Phase 1**, the read-only scanner (command slots, scripts, message codes, conditions and triggers, movement routes). **Phase 2**, changing IDs (plan, apply, undo, the rescan proof), smoke-tested by the author on a real game; the optional label update in `System.json` is moved to the ideas for later. **Phase 3**, structure (blocks, list patching, the corpus and `check`), the syntax of the readable text and the printer with its `print` command (**Phase 4**) are done. **Phase 5**: the parser (gate R3), `check-text`, `plan-text` and `apply-text` (gate R4, Undo) are done and smoke-tested by the author on a real game (R5); range splitting for reassign is done too, so **Phase 5** is complete. **Phase 6**, the window, is done: tree, inspector, scan results, change IDs, text edits of a page, several files or the whole project (find and replace), and the list of changes with Undo, smoke-tested on Windows by the author on a real game; its code is split into small parts (`viewmodel/`, the window's mixins, the smoke test's steps) so that each can be read and reviewed on its own. In **Phase 7**, editor colours for `.rpgsa` (VS Code, Vim) and the first story lint rules (`lint`) are done; the language server, plugin schemas and dialogue to events are not.

## The road, in one picture

![The phases of the roadmap, with the current one marked](docs/roadmap.svg)

The picture is drawn from this file: the summary lines below and the checkboxes of each phase. After ticking a box, run `python scripts/make_roadmap_svg.py`; the tests fail if the picture is out of date.

```
 Phase 0  foundations ............ table, byte-exact patching          done
 Phase 1  read ................... records, walker, scanner, "where is ID n?"   done
 Phase 2  reassign ............... plan, apply, undo, rescan proof (numbers only)
 Phase 3  structure .............. page lists, blocks (lift and lower), the corpus gates
 Phase 4  read the story ......... the readable text, one way
 Phase 5  write the story ........ the parser, plan-text, apply-text, range splitting
 Phase 6  explore ................ a window: tree, inspector, source, then scan and apply
 Phase 7  later .................. plugin schemas, dialogue to events, interop
```

Phases 1 and 2 are the concrete request and come first on purpose: they give users something useful, and they exercise the table and the patcher on real projects before the text format exists. Phases 3 to 5 are the compiler-style pipeline (JSON, blocks, text, blocks, JSON) that four independent brainstorms proposed; the order inside it follows the rule *prove the plumbing on raw data first, then add the pretty parts*.

## Guiding principles

1. **Round-trip first** — Readable form → JSON must produce engine-acceptable data. Prefer failing loudly over silent corruption.
2. **Dry-run by default** — Scans and previews never modify the project until the user explicitly confirms.
3. **Literal IDs only (for reassign)** — Dynamic references (`$gameSwitches.value(x)` where `x` is not a number) are reported, never rewritten automatically.
4. **Sibling, not fork** — Asset-level work stays in [rpg-asset-tools](https://github.com/volpison/rpg-asset-tools). This repo owns event *logic* and representations of it. (Asset Tools’ roadmap points here for ID reassign.)
5. **Small vertical slices** — Prefer a thin end-to-end path (one command family, one map) over a wide half-finished surface.
6. **One command table is the source of truth** — Every command code with the role of each parameter. The printer, the parser and the ID scan all read it; nothing else knows where an ID can hide.
7. **Lossless by construction** — A command we do not know is kept as a raw node (code, indent and parameters as they were) and printed on one line as JSON. Indent levels and the closing `code 0` entries survive.
8. **Only what is edited changes** — Untouched files stay byte-identical; an edited file changes only the bytes of the edited numbers, or of one page's command list. A one-ID change is a one-line Git diff.
9. **Prove it by scanning again** — After any apply, rescan: the old ID must have no hits, and the new ID must have exactly its old hits plus the moved ones.
10. **The JSON stays the source of truth** — The readable text is a view and an edit session, not a second copy to keep in sync.
11. **Measure on real data** — A claim about MZ's format is tested on real project files (and the engine source) before it is built on. Brainstorms are input, not evidence.
12. **House rules from the first commit** — Work on a branch, one topic per pull request with a "Check before merging" list, a decisions log, versioned data formats, tests run before pushing, and honest notes about what was and was not verified.

---

## Phase 0 — Foundations (done)

- [x] Project skeleton, house rules, CI (docs and Windows tests)
- [x] **Command table** of MZ command codes with the role of every parameter, from MZ's own definitions, with a spec test and real-data tests (see [Tests](docs/technical/testing.md))
- [x] Strict JSON reader with byte ranges, integer patcher that proves nothing else changed, safe file write

**Exit criteria (met):** a number in a real map can be changed with only its bytes differing, and the check that proves it is itself tested.

---

## Phase 1 — Where is it used? (read-only)

**Goal:** the model, the walker and the scanner. Useful on its own ("where is switch 10 used?") and the base of reassign.

- [x] **Records** (`code`, `indent`, `parameters`, location as a JSON path) and a **walker** over every command list of a project: map event pages, common events, troop pages, and the lists nested in move routes. Malformed entries are reported, never crash the walk
- [x] **Scanner** over the command slots the table names: Control Switches and Variables (a variable as operand included), Conditional Branch (switch, variable compared with a variable), and every other command the table lists (Input Number, Select Item, Change Gold / Items / Weapons / Armors, Transfer Player and Set Event Location by variable, pictures, Get Location Info, actor and enemy commands …). The table decides, not guesswork; each slot says whether the command sets, reads or tests the ID
- [x] A Control Switches or Variables **range** that contains the ID is reported as a range, apart from the hits
- [x] **Honest coverage:** commands that can hold an ID but are not read yet (plugin commands) and codes the project does not know are listed in every report, so "no hits" never means "not looked at"
- [x] Report (file, event, page, command, what it does with the ID) and `scan` on the command line
- [x] **Script literals** (`$gameSwitches.value(10)`, `.setValue(10, …)`, `._data[10]`, variable equivalents) wherever a script can sit: script commands, branch scripts, the Control Variables script operand
- [x] An expression (`$gameSwitches.value(10+1)`) is not a hit for 10: it is reported as dynamic
- [x] **Text codes** `\V[n]` in message text (variables only: core MZ has no text code for switches)
- [x] **Page conditions** (maps, troops), enemy action switch conditions and common event trigger switches (only the ones the engine reads: a condition switched off is ignored)
- [x] **Movement routes** read, so that 205/505 and the pages' own movement leave the list of gaps (Switch ON/OFF steps and scripts inside routes)

**Exit criteria:** on a real project (a copy) the report is reviewable, has no crashes, every case has a passing test, and every command code in the project is either in the table, a listed gap, or known to hold no ID.

---

## Phase 2 — Change IDs (apply)

**Goal:** the concrete request: every `Set Switch 10` and `If Switch 10` becomes 47. Numbers only: it uses `IntPatch` and nothing else.

- [x] Plan and preview (command line first), grouped by file; "this changes nothing yet" is explicit
- [x] Conflict checks: refuse a **new ID that is already used**; a **range** that contains the old ID is reported and left unchanged (splitting it is Phase 5); warn about dynamic references to the old ID
- [x] Batch: several old → new pairs in one plan (swaps and chains in one go)
- [x] `apply`: signature check (refuse if files changed since the scan), a project-local backup per operation, per-file write through the safe writer, rollback on failure, an Undo entry
- [x] **Rescan after apply**; fail loudly unless the old ID has zero hits, the new ID has exactly its old plus the moved hits, and every file the plan did not name has the same checksum as before

**Exit criteria:** dry-run on a real project is reviewable; apply and undo on a disposable copy leave the project loadable and the rescan check passes; the author's smoke test on a real copy passes.

**Known limits (documented, not hidden):** save files made before the change keep the old ID; plugin code is not rewritten; plugin parameters and command arguments are handled only when the plugin declares them as a switch or variable.

---

## Phase 3 — Structure (the plumbing for the text)

**Goal:** prove on raw data that command lists can be lifted into blocks and lowered back, and that a single page's list can be replaced, *before* any text format exists. This is the "raw passthrough first" idea of the brainstorms, with the gates made measurable.

- [x] **The corpus:** a hand-made project committed in `tests/corpus.py` (no real game text; every block shape, and the shapes the rules must refuse), plus a command (`check`) that runs the same gates on a whole real project locally. Checked locally on two real games, the second with 366 files and plugin commands
- [x] The span reader also reports the byte range of every **list**
- [x] **Block rules in the command table** (opener, middle, closer, continuation), as a function of the parameters: Battle Processing has branches only when Can Escape or Can Lose is set
- [x] `lift` and `lower`, with a *raw* node for everything unknown. Indent is derived, never stored
- [x] `ListPatch`: replace one page's list; refuse if the file's list is not the one the plan saw; prove everything outside it unchanged
- [x] Gates R1 and R2 of [the pipeline page](docs/technical/pipeline.md#round-trip-contracts) on the whole corpus, in CI

**Exit criteria:** R1 and R2 pass on every list of the corpus, including lists made only of raw nodes; a `ListPatch` that changes nothing leaves the bytes identical.

---

## Phase 4 — Cryptic → readable (one way)

**Goal:** print blocks as stable, line-oriented text. Read-only: nothing here can change a project.

- [x] **The syntax, decided in its own pull request** ([the syntax page](docs/technical/syntax.md)) from real lists, under the rules on the pipeline page (dialogue cannot collide with syntax, JSON-quoted strings, one-line `raw`, ASCII keywords in the editor's words, deterministic, versioned header), with a decision-log entry for each choice
- [x] Printer, first version: every command as a `raw` line, with the block words and `|text|` lines; golden tests for the corpus
- [x] Printer, the families in order of frequency: every command seen in the three real games has words (switches and variables, branches, text and choices, comments and scripts, loops, labels, common events, waits, sounds, pictures, plugin commands, screen effects, moving the player, changes of state, battles, shops and movement routes). Left as exact `raw` lines until a project needs them: the actor changes (311 to 318) and the rare condition kinds
- [x] `print` on the command line for one event or page, one file or the whole project (to the console or to a folder of `.rpgsa` files); golden tests for the corpus and for every family
- [x] The user guide gets its first real page: how to read the text

**Exit criteria:** the printed text of a real project is readable and deterministic; every unknown command is a `raw` line; golden tests pass.

---

## Phase 5 — Readable → cryptic (write the story back)

**Goal:** parse the text back into command lists the editor and engine accept, and write only the pages that changed.

- [x] Parser for the Phase 4 syntax that accepts only what the printer could produce (plus the documented freedoms) and refuses the rest with a line and column, never a partial list
- [x] Gate R3: `parse(print(x)) == x` on the corpus; a table of bad inputs that must be refused
- [x] `check-text`: read edited `.rpgsa` files and report the first mistake of each with file, line and column (changes nothing, needs no project)
- [x] Gate R4: after an edit only the intended values changed
- [x] Base fingerprint: `print` writes `#! base sha256:...` (a fingerprint of the file's command lists) so that `apply-text` can refuse text printed from event logic that has changed since
- [x] `plan-text`: parse, match to the project by file, event and page, refuse old text, find the changed lists, preview them as a diff (changes nothing)
- [x] `apply-text`: plan, preview as a diff, signature check, backup, `ListPatch` per **dirty list**, rollback, Undo, and a check after writing (gate R4: nothing else changed, the lists say what the text said, the files print and read back, no new read problem)
- [x] **Range splitting** for reassign: a range that contains the ID becomes the parts before, the new ID and the parts after
- [x] Documented limit: between a print and an apply, edit in the text or in the editor, not both: old text is refused (the base fingerprint) and you print again; there is no three-way merge

**Exit criteria:** a page can go JSON → text → JSON and open in RPG Maker MZ with unchanged behaviour (R5, by the author's smoke test); a one-line text edit is a one-event diff; reassign handles ranges.

---

## Phase 6 — Explore (the window)

**Goal:** an **AST explorer**: understand a project's events without reading JSON. Read-only first.

- [x] The explorer model (`explore.py`) and a text view of it (`explore`): tree of file → event → page → blocks, with a summary per node, raw nodes marked, and per node the records and text lines it is made of (an explicit source map)
- [x] The window shows that tree (PySide6, a separate package that calls the same functions)
- [x] Inspector in the window: the node's properties, its original records and the text lines it came from, selected together (the data is `explore.inspect`)
- [x] Scan results in the window: pick a switch or variable, see every hit, jump to it
- [x] Preview and apply for reassign (and Undo), through the same plan, backup and undo as the command line
- [x] The same for text edits (`plan-text` / `apply-text`): edit the text of one page in the window, preview the diff, apply, Undo
- [x] Edit the text of a whole event or file, or of several files at once (tabs, or your own editor), with one preview, one Apply, one backup and one Undo
- [x] Find and replace in the text of the whole project: list every place, untick, preview, apply as one change
- [x] A list of every change with its backup (Edit → Undo and backups…), putting back any one that can be put back
- [x] Logic stays out of the window: it calls the functions the command line calls. Real-window behaviour gets a step in the smoke test; pure logic gets unit tests

**Exit criteria:** a user can open a project, inspect one page and run a scan without the command line; the smoke test on Windows passes.

---

## Phase 7 — Later (exploratory)

- [ ] **Plugin schemas:** an optional file describing a plugin command's arguments (including which are switches or variables), upgrading `raw` nodes to named ones for that project; lets reassign and the scanner cover them
- [ ] **Dialogue / text → events:** structured scenes (markdown-like or YAML) to Show Text, choices and waits, inserted into a page; must round-trip through Phases 4 and 5
- [x] **Editor support** for the text files (`.rpgsa`): a VS Code grammar (TextMate), a Vim syntax file and indent/fold rules, generated from the word tables (`editorwords.py`) so that they cannot drift (a test fails when they are stale or when the printer writes a word they lack); colours for keywords, named arguments, `|text lines|` with their `\C[2]` message codes, and the JSON after `@`
- [ ] **Language server** (optional, a separate package so that the core stays standard-library only): errors as you type, go to definition for `call common event 80`
- [x] **Story lint, first rules** (`lint`, read-only): a picture shown and never erased, a list that erases only some of the pictures it shows, an autorun page that cannot end, a parallel page that keeps a switch on that only a later, stricter page turns off, a list that saves the music and never plays it back. It says what it could not look at (plugin commands, computed picture numbers).
- [ ] **More lint rules and the window:** a jump to a label that does not exist, a loop with no exit, a page group whose conditions leave a gap; findings as rows in the window that jump to the page; rules that read a per-game file (with the plugin schemas)
- [ ] Interop with rpg-asset-tools ("open this map's assets")
- [ ] Packaging and versioned releases

---

## Brainstorm — ideas worth considering later

These are **not** commitments. Capture only.

| Idea | Notes |
|------|--------|
| Diff two versions of a map in readable form | Easier code-review of story changes; the text form from Phase 4 makes it cheap |
| “Where is switch N used?” report | This is Phase 1 now; it can ship on its own |
| Batch reassign from a CSV (old_id → new_id) | Power-user workflow after single-ID path works |
| Plugin command registry | Optional YAML/JSON describing `@command` shapes for prettier plugin lines |
| Plugin command registry also for ID roles | Lets reassign handle plugin arguments declared as switch / variable |
| Update labels in `System.json` after a reassign (optional, off by default) | Judged not important by the author (2026-12-03); numbers move, the editor's labels stay as they were |
| More story lint rules | Unreachable pages, empty branches, switches set but never read (the first four rules exist: `lint`) |
| Export a single event as a snippet for sharing | Without shipping the whole map |
| Three-way merge of text edits and editor edits | Not planned; would need a merge on blocks. For now: one or the other per page |

---

## Explicitly deferred / out of scope for now

- Editing `System.json` switch/variable *names* as a primary feature (labels only; optional side effect of reassign)
- Rewriting compiled plugin JS
- Save-file migration when IDs change (document the limitation instead)
- MV-only projects (MZ first; MV may share a lot but is not the initial target)

---

## Success metrics (project level)

1. A developer can print and round-trip a non-trivial map without opening RPG Maker, and the check that proves it runs on every change.
2. Switch/variable reassign has a dry-run that a careful user trusts enough to apply on a copy, and a rescan proves the result.
3. Failures are visible (parse errors, unsupported codes, dynamic refs) rather than silent.
4. The tool never claims to support more command shapes than the tests cover.

---

*Last updated: redesigned after four brainstorms (DeepSeek, Gemini, Grok, ChatGPT) were compared with real maps; see [the pipeline page](docs/technical/pipeline.md) and [the decision log](docs/technical/decisions.md). Adjust phases as implementation teaches us what is hard.*
