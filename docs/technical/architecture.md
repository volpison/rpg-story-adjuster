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

## Folders

```
rpg_story_adjuster/   the package (flat modules; the core has no dependencies)
tests/                unittest tests, mirroring the package
docs/                 user guide and technical pages
scripts/              the docs check and the version script (Node, no dependencies)
```

Modules appear with their phase. Present: `commands/table.py` (the command table). Planned: `model` (a command and where it came from), `commands/` (the table), `walker` (every command list of a project), `scan` (where is switch or variable N used), `jsonio` (the boundary), `plan` and `apply` (reassign), `printer` and `parser` (readable form), `cli`.

## How to add a command to the table

1. Find its parameter shape in MZ's own definition (see [Tests](testing.md)), not in memory or in an example.
2. Register it in `commands/table.py` with a function that returns the roles of the slots that hold a switch or variable ID, a script or text. If the roles depend on other parameters, say which in a comment.
3. Add one case per shape to `SPEC` in `tests/test_command_table.py`, with the parameters copied from the definition. A registered code without a case fails the tests.
4. If the command is a known gap, remove it from `KNOWN_GAPS` in the same change.
5. Add a scan test for each role when the scanner exists.
