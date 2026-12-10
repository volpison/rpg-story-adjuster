# The pipeline: from MZ JSON to readable text and back

This page is the design of the whole conversion chain, written down once so that every later change has a place to fit. It merges four independent brainstorms (by DeepSeek, Gemini, Grok and ChatGPT) with what the real maps and the engine source showed. Which ideas were taken, changed or left out, and why, is in [the decision log](decisions.md). The order of the work is in [the roadmap](../../ROADMAP.md).

```
 data/*.json ──read──▶ command records ──structure──▶ blocks ──print──▶ readable text
   (bytes)              (flat, evidence)     (lift)    (tree)             (the DSL)
      ▲                      │                  ▲          │                  │
      │                      ▼                  │          ▼                  ▼
      │                   scanner            lower ◀──── parse ◀─────────── edited text
      │                (where is ID n?)          │
      └──── patch: IntPatch (a number) or ListPatch (one page's command list), then prove ◀──┘
```

## Five ideas that hold the design together

1. **The JSON file stays the source of truth.** The readable text is a view and an edit session, not a second copy to keep in sync. (DeepSeek's "the DSL is canonical, the editor is read-only" workflow suits a game built from text; this tool serves people who keep editing in RPG Maker MZ.)
2. **Two representations of a command list, each for what it is good at.**
   * *Records* (flat): exactly what the file says, one record per command: `code`, `indent`, `parameters`, and where it came from. The scanner, the walker and the proof work on records. Nothing is ever inferred here.
   * *Blocks* (a tree): the structure the records express (a branch with its body, a choice with its branches). Only the printer, the parser and structural edits use it. A tree is a derived reading of the records, never the only place the data lives.
3. **One command table decides everything about a command**: which slots hold a switch or variable, which are text or script, and (new) how the command opens or closes a block. Printing, parsing, scanning and lifting read it; nothing else knows these things.
4. **Never lose, never guess.** A command the table does not know is a *raw* node: its code, indent and parameters are kept as they were, printed on one line as JSON, and written back unchanged. The text that cannot be parsed with certainty is refused, not repaired.
5. **Change the fewest bytes, then prove it.** A file nobody edited is never rewritten. An edited file changes only the bytes of the edited values, or of one page's command list. Every write ends with a re-read that checks nothing else changed.

## What the real maps showed (ten maps of a real game)

Measured while writing this page, so the plan rests on data, not on the brainstorms' assumptions:

* **Indentation can be derived from structure.** In all 161 command lists (835 commands), the stored `indent` equals the depth that follows from the block rules (the body of a branch is one deeper; Else, End and the other closers sit at the opener's level). So the text form does not need to carry indentation as data, and the parser can rebuild `indent` exactly.
* **Whether a command opens a block can depend on its parameters.** Battle Processing (301) has the branches If Win, If Escape and If Lose, and an End, *only when Can Escape or Can Lose is set*. With both off (`[0, 2, false, false]`) there are no branch commands at all. A table that only says "301 is a block opener" gets the structure wrong; the first design attempt would have. The block rules therefore live in the command table as a function of the parameters, like the ID roles.
* **A page's command list can be re-serialised byte for byte.** For all 161 page lists, compact JSON (`separators=(",", ":")`, UTF-8 not escaped) gives exactly the bytes the file has. So replacing *one page's list* in a file, and nothing else, is safe: the new bytes use the same layout as the old ones. This is what makes edits that add or remove commands (the text parser, splitting a range) possible without rewriting the file.
* **Move routes are nested.** Set Movement Route (205) carries a whole list of route commands inside its parameters, followed by 505 continuation lines. The maps use route steps such as turn, wait and script; Switch ON/OFF steps (which would hold IDs) did not occur, but the format allows them. Still a known gap, and the next one to close after the scanner.
* **Not yet measured:** Common Events, Troops, plugin-heavy projects. The ten maps are all from one project and one set of plugins. Phase gates ask for more material before they are called done.

## Layers and modules

| Layer | Module | State |
|---|---|---|
| Bytes: strict reader with a byte range per scalar and, on request, per list and object | `span.py` | present |
| Patch one number, prove nothing else changed | `patch.py` (`IntPatch`) | present |
| Write a file safely (temporary file, replace) | `jsonio.py` | present |
| Command table: ID roles, text, script, block rules | `commands/table.py` | present |
| Records and where they came from | `model.py` | planned |
| Every command list of a project, with a location | `walker.py` | planned |
| Find an ID | `scan.py` | planned |
| Records ⇄ blocks (lift, lower) | `blocks.py` | present |
| Replace one page's list, prove the rest unchanged | `patch.py` (`ListPatch`, `patch_lists`) | present |
| Plan, apply, undo | `plan.py`, `apply.py` | planned |
| Blocks → text | `printer.py` | present: every command that occurs in the three real games has words; the actor changes stay `raw`; the `print` command writes it |
| Text → records | `parser.py` | done (reader) |
| Text → plan | `textplan.py` | done (`plan-text`, read only) |
| Plan → project | `apply.py` (`apply_text_plan`), check in `textverify.py` | done (`apply-text`, with backup, rollback, Undo) |
| Command line | `cli.py` | planned |
| Window (explorer) | `gui/` | last |

Dependency rules, which tests and review should hold to: the printer and the parser each depend on the blocks and the table, never on each other; the scanner works on records and does not know the text form; nothing above `jsonio` touches the disk; the GUI calls the same functions as the command line and contains no rules.

### Records (`model.py`)

A frozen record: `code`, `indent`, `parameters` (as read), and a `Location` (file, path into the JSON, such as `("events", 3, "pages", 0, "list", 12)`). The location is the same path the patcher uses, so a scan hit, a plan and a patch all point at the same place by construction. Plain frozen dataclasses with named fields; no generic "node with a dict of properties" (ChatGPT's sketch), because an untyped payload lets a wrong shape pass silently.

### Blocks (`blocks.py`)

`lift(records) -> blocks` and `lower(blocks) -> records`. Node kinds follow the commands that have structure: a plain command, a text (101 with its 401 lines), a script (355 with 655), a comment (108 with 408), a branch (111, Else, End), choices (102 with its When branches and End), a loop (112, 413), battle processing (301 with its result branches), and *raw*. Each node keeps the records it came from, so the text can be traced back to the file (the explorer needs this). Strings and numbers a node holds are the ones in the file; defaults are never added.

Gate: `lower(lift(list)) == list` for every command list of the corpus, and the derived `indent` equals the stored one.

How it is built (see the decision log, 2026-12-01): the nodes are `Command` (with its continuation lines), `Block` (an opener with its head body, its sections and its end), `Section` and `Raw`. Every body, the top of the list included, ends with a code 0 line at its own indent (the empty line the editor shows); `lower` writes it, so an empty body is just no nodes. `lift` checks itself by lowering what it built; a list that does not follow the table's block rules comes back as one list of `Raw` nodes (`Lifted.raw`), which lowers to exactly what it was. So R2 holds for every list by construction, and the number that matters is how many lists fall back to raw.

### Patching a page's command list (`ListPatch`)

An edit that changes the number of commands cannot be a patch of numbers. `ListPatch(path, old_list, new_list)` replaces the bytes of one `list` array. It refuses when the list on disk is not the one the plan saw (the file changed), serialises the new list in MZ's compact layout, re-parses, and proves that everything outside that list is unchanged. Only *dirty* pages (those whose text was edited) are touched (Gemini's per-page dirty flag); all other pages and all other files stay byte-identical, so one edited event is one small Git diff.

### The readable text (the DSL)

The syntax is decided on [its own page](syntax.md), from real lists; the rules it had to obey (all four brainstorms agreed on most of them) are:

* One command per line; blocks by indentation or braces (one of them, chosen once). The printer always produces the canonical form; the parser accepts only what the printer could have produced, plus a defined set of whitespace and comment freedoms.
* **Dialogue and script lines cannot collide with the syntax.** Message text that contains `if`, `else`, `{` or `//` must never be read as a command. Every dialogue line carries a prefix (Gemini's `|`), or the text is a quoted string.
* Strings inside arguments are JSON-quoted, so accents, quotes and line breaks survive.
* **`raw`**: any command without a table entry prints as one line with its code and JSON parameters, and parses back to exactly that. A project made only of plugin commands still round-trips (DeepSeek's "ugly but correct").
* Plain ASCII keywords, named in the words of the RPG Maker MZ editor, so the text is easy to diff and to search on any system. (Grok's `◆` glyph mirrors the editor but is hard to type and search.)
* Arguments are named, and a parameter is printed even when it equals MZ's default; the text never silently drops or invents a value.
* Deterministic: the same blocks always give the same text.
* The text carries a header naming its source (file, event, page) and the format version; a text without it, or from a newer version, is refused.

### Reassigning IDs on top of it

The scanner finds literal IDs through the table's roles. The reassign plan uses an `IntPatch` for every slot that holds exactly the old ID. A *range* (Control Switches 10 to 15, Control Variables) that contains the ID is split into the parts before, the new ID and the parts after: the one command becomes several in the same list (a `ListPatch`, made first, with the other edits of that list folded in; `IntPatch` for the rest, made second). After the write, the scanner runs again and the counts must match (old ID zero hits and in no range, new ID exactly old plus previous; a split ID leaves its range as a command of one ID, two numbers), and untouched files must have the same checksum as before.

### The explorer (window)

Read-only first (ChatGPT's recommendation, and it is right): pick a file, event and page; a tree of blocks; the selected node's properties; the JSON records and the text lines it came from, selected together. Raw and partly understood nodes are labelled as such. It calls the same functions as the command line. Editing in the window, if it ever comes, goes through the same plan, preview, apply and undo.

## Round-trip contracts

These are tests, and each phase of the roadmap names the ones it must pass. "Corpus" means the hand-made project in `tests/corpus.py` (every block shape, and the shapes the rules must refuse), plus, for the project's author, `check`, which runs the same gates on a whole real project locally (real maps hold game text and are not committed).

| Level | Contract | Proved by |
|---|---|---|
| R0 | A file nobody edited is not written, and its bytes are unchanged. | apply on a project with no plan; checksums |
| R1 | The compact serialisation of a page's command list equals the bytes in the file. | `check` and the corpus test (51,415 of 51,415 lists on a real 366-file game) |
| R2 | `lower(lift(list))` equals the list as the file holds it (value, kind and key order), and `indent` is derived, not stored. | `check` and the corpus test |
| R2b | A `ListPatch` that replaces each list by its own lowered form leaves the file's bytes identical. | `check` and the corpus test |
| R3 | `parse(print(blocks)) == blocks`; the printer is deterministic; the parser refuses what it cannot read with certainty (broken branch, bad indent, unknown keyword) and never returns a partial list. | corpus test plus a table of bad inputs |
| R4 | After an edit, only the intended values changed, and the rescan agrees. | the patch proofs and the rescan |
| R5 | The result opens in RPG Maker MZ and plays the same. | the author's smoke test (cannot be run in this repository's CI) |

## What this design does not promise

* Command shapes the table does not know are kept, not understood; the scan says "not covered" for them (movement routes and plugin commands today).
* Merging text edits with editor edits of the same page (a three-way merge) is not planned: for a given page, edit in the text or in the editor between two applies, not both.
* Reordering, deleting or inserting commands from the text is possible only after R2 and R3 hold on enough real material; until then the text is read-only.
