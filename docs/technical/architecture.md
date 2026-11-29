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

Modules appear with their phase. Planned: `model` (a command and where it came from), `commands/` (the table), `walker` (every command list of a project), `scan` (where is switch or variable N used), `jsonio` (the boundary), `plan` and `apply` (reassign), `printer` and `parser` (readable form), `cli`.

## How to add a command to the table

1. Find its parameter shape in MZ's own definition (see [Tests](testing.md)), not in memory or in an example.
2. Register it with a function that returns the role of each parameter. If the roles depend on other parameters, say which in the function's docstring.
3. Add the code to the spec test with the shape copied from the definition, and a fixture in the real shape.
4. Add a scan test for each role.
