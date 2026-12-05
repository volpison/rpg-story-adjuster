# Changelog

What changed for users, newest first. Format: [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow [Semantic Versioning](https://semver.org/). Write for the people who use the program, not for developers.

## [Unreleased]

### Fixed
- Printed `.rpgsa` files have a second line, `#! base sha256:...`, the fingerprint of the events the text was printed from. It prepares putting edited text back into a project safely; leave the line as it is. `check-text` says when a file has none. Files printed before this change are still read.
- A search of a project with plugin commands no longer calls itself incomplete because of the editor's copy of the plugin command's arguments (command 657), which the game ignores.

### Added
- `python -m rpg_story_adjuster check-text FOLDER_OR_FILE` checks that edited `.rpgsa` text files can be read back, and says where the first mistake of each file is (`file:line:column: what to do`). It changes nothing and needs no project. It does not put the text into your game yet. See [Read your events as text](docs/user-guide/read-your-events-as-text.md).
- `python -m rpg_story_adjuster print PROJECT --file Map014.json` shows a data file (or, with `--event N` and `--page N`, one event or page) as readable text, one line per command. `print PROJECT --out FOLDER` writes one `.rpgsa` text file per data file into a folder outside the game's data folder. It never changes your project. Commands without words yet are written as exact `raw` lines. See [Read your events as text](docs/user-guide/read-your-events-as-text.md).
- `python -m rpg_story_adjuster check PROJECT` reads every event list of a project and proves that each one survives being turned into blocks and written back exactly. It changes nothing. See "Check that your project survives the tool".
- `python -m rpg_story_adjuster apply PROJECT --switch 10:47` gives a switch or variable a new number in your project, with a backup, a check that no file changed since it was read, and a check after writing that every old number lost its editable uses (uses it cannot edit, such as ranges, scripts and messages, keep the old number and need `--confirm`) and every new number holds exactly the moved ones. If anything fails, the files are put back. `python -m rpg_story_adjuster undo PROJECT` puts the last apply back, byte for byte. Only one apply or undo can run at a time. Close the RPG Maker editor first, and work on a copy the first time. See [Give a switch or variable a new number, and undo it](docs/user-guide/apply-and-undo.md).
- `python -m rpg_story_adjuster plan PROJECT --switch 10:47` (or `--variable`, several pairs allowed) previews giving a switch or variable a new number. It shows every place that would change, refuses a new number that is already used or that the game does not have, and lists the uses it cannot edit (ranges, scripts, messages). **It changes nothing in your project**; `apply` (below) carries a plan out. See [Preview giving a switch or variable a new number](docs/user-guide/preview-new-numbers.md).
- `python -m rpg_story_adjuster scan PROJECT --switch N` (or `--variable N`) finds where a switch or variable is used in event commands: file, event, page, command, and whether the command sets, reads or tests it. It never changes your project and always says what it did not search (plugin commands are not searched yet). It also lists the conditions that start things: event page conditions (switch 1, switch 2, variable), troop page switches, common event trigger switches and enemy action switches. It also finds scripts that name the number (`$gameSwitches.value(10)`) and message texts that show a variable (`\V[10]`), and lists numbers that a script computes (`value(x)`) apart, as "may or may not be this one". It also reads movement routes: the Switch ON and Switch OFF steps of a Set Movement Route and of an event's own movement, and scripts inside them. See [Find where a switch or variable is used](docs/user-guide/find-where-used.md).

<!--
When releasing: rename "Unreleased" to "[x.y.z] - YYYY-MM-DD", add a fresh Unreleased above it.
Sections: Added, Changed, Fixed, Removed. Delete the empty ones.
-->
