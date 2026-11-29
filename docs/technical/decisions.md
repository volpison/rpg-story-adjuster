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
