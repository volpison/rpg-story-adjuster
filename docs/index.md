# Documentation

Every page of the documentation. The docs check fails if a page is missing here.

## For users

| Page | What it covers |
|---|---|
| [Getting started](user-guide/getting-started.md) | What the tool is for and what to expect |
| [Find where a switch or variable is used](user-guide/find-where-used.md) | Ask "where is switch 10 used?" and read the answer |
| [Preview giving a switch or variable a new number](user-guide/preview-new-numbers.md) | See what would change if switch 10 became switch 47, and why a plan is refused |
| [Give a switch or variable a new number, and undo it](user-guide/apply-and-undo.md) | Apply a plan with a backup, check the result, and undo it |
| [Check that your project survives the tool](user-guide/check-your-project.md) | Run the read-only `check` before you trust the tool with a big project |
| [Look for forgotten things in your events](user-guide/find-story-bugs.md) | Run the read-only `lint`: pictures that are never erased, pages that cannot end, and how to read a finding |
| [See which plugin commands your game uses](user-guide/list-plugin-commands.md) | Run the read-only `plugins`: every plugin command with how often it is used and an example |
| [Read your events as text](user-guide/read-your-events-as-text.md) | Print a map, an event or the whole project as readable text, and how to read it |
| [Explore a project as a tree](user-guide/explore-your-project.md) | Show files, events, pages and the commands of a page with the records and text lines each one is made of |
| [Explore a project in a window](user-guide/window.md) | Open the same tree in a read-only window (needs PySide6), with records and text side by side |
| [Colour your events in an editor](user-guide/editor-support.md) | Install colours and indent rules for `.rpgsa` files in VS Code or Vim |

## For developers

| Page | What it covers |
|---|---|
| [Contributing](contributing.md) | How changes are made, what CI does, how a release is made and where the version lives |
| [Architecture](technical/architecture.md) | The layers, the folders and how to add a command to the table |
| [The pipeline](technical/pipeline.md) | The design of the whole chain from MZ JSON to readable text and back, and what the real maps showed |
| [The readable text: syntax](technical/syntax.md) | What the printed text of an event list looks like, and why, from real lists |
| [Tests](technical/testing.md) | How the project is tested, why fixtures must have the real MZ shape, and what CI checks |
| [Design: what plugin commands do](technical/plugin-effects.md) | A proposed file that says what each plugin command can touch, so the lint rules hedge less (a design, not built) |
| [Decision log](technical/decisions.md) | What was decided, and why |

The [roadmap](../ROADMAP.md) says what the project is for, what it is not and what comes next.
