# Colour your events in an editor

The `.rpgsa` files that `print --out` writes are plain text. With a little help your text editor can colour them: headings, commands, `|text lines|` and the message codes inside them (`\C[2]`, `\V[3]`), numbers, named values such as `ON` or `bottom`, and the JSON after `@`. It also knows `#` starts a comment, and indents the lines inside `if`, `loop`, `show choices`, `battle`, `shop` and `set movement route`.

The colours do not change your files and do not change what the tool reads. They only help your eyes.

The files for the editors are in the `editors` folder of the tool.

## Visual Studio Code

1. Copy the folder `editors/vscode` into the folder of your VS Code extensions, and name the copy `rpg-story-adjuster.rpg-story-text-0.0.0` (VS Code wants *publisher.name-version*; the version is the one in `package.json`). You do not edit `extensions.json`. On Windows that folder is `.vscode\extensions` inside your user folder; on Linux and macOS it is `~/.vscode/extensions`.
2. Close every VS Code window (check that no VS Code is left running) and open it again.
3. Open an `.rpgsa` file. The language in the bottom right corner should say "RPG Story Text". If it says "Plain Text", click it and choose "RPG Story Text".

If nothing is coloured, try the extension without copying anything: in a terminal run `code --extensionDevelopmentPath="PATH\TO\editors\vscode"` and open an `.rpgsa` file in the window that opens. In VS Code, the command "Developer: Show Running Extensions" tells whether "RPG Story Text" is loaded.

## Vim and Neovim

Copy the four folders inside `editors/vim` (`syntax`, `ftdetect`, `ftplugin`, `indent`) into your Vim folder: `~/.vim` on Linux and macOS, `vimfiles` in your user folder on Windows (for Neovim: `~/.config/nvim`, on Windows `AppData\Local\nvim`). Files ending in `.rpgsa` are then coloured, indented with two spaces and folded by indent (`zc`, `zo`).

## If the colours look wrong

* A command shown in the plain text colour is a command the colours do not know. It may still read back correctly: `check-text` is the judge of that, not the colours.
* The colours come from the same word tables as the printer and the parser. After a new version of the tool, copy the `editors` folder again.

## For developers

The files are generated: `python scripts/make_editor_support.py` writes them, `--check` tells whether they are out of date (a test does the same). See [the architecture](../technical/architecture.md).
