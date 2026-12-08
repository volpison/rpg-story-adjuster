# Colour your events in an editor

The `.rpgsa` files that `print --out` writes are plain text. With a little help your text editor can colour them: headings, commands, `|text lines|` and the message codes inside them (`\C[2]`, `\V[3]`), numbers, named values such as `ON` or `bottom`, and the JSON after `@`. It also knows `#` starts a comment, and indents the lines inside `if`, `loop`, `show choices`, `battle`, `shop` and `set movement route`.

The colours do not change your files and do not change what the tool reads. They only help your eyes.

The files for the editors are in the `editors` folder of the tool.

## Visual Studio Code

You need Node.js 22 or newer (`node --version`; on Windows `winget install OpenJS.NodeJS.LTS` installs the current one). In a terminal, in the folder `editors/vscode` of the tool:

```
npx @vscode/vsce package --allow-missing-repository --out rpg-story-text.vsix
code --install-extension rpg-story-text.vsix
```

`vsce` asks about a missing LICENSE file; answer `y`. Then close every VS Code window and open it again. Open an `.rpgsa` file: the language in the bottom right corner should say "RPG Story Text". If it says "Plain Text", click it and choose "RPG Story Text". After a new version of the tool, build and install the `.vsix` again (copying the folder does not update an installed extension). To remove it, uninstall "RPG Story Text" in the Extensions panel.

To try it once without installing, run `code --extensionDevelopmentPath="PATH\TO\editors\vscode"` and open an `.rpgsa` file in the window that opens. "Developer: Show Running Extensions" in the command palette tells whether "RPG Story Text" is loaded.

## Vim and Neovim

Copy the four folders inside `editors/vim` (`syntax`, `ftdetect`, `ftplugin`, `indent`) into your Vim folder: `~/.vim` on Linux and macOS, `vimfiles` in your user folder on Windows (for Neovim: `~/.config/nvim`, on Windows `AppData\Local\nvim`). If your `vimrc` does not have them yet, add the lines `filetype plugin indent on` and `syntax on`. Files ending in `.rpgsa` are then coloured, indented with two spaces and folded by indent (`zc`, `zo`).

## If the colours look wrong

* A command shown in the plain text colour is a command the colours do not know. It may still read back correctly: `check-text` is the judge of that, not the colours.
* The colours come from the same word tables as the printer and the parser. After a new version of the tool, install the VS Code extension again (see above) and, for Vim, copy the four folders again.

## For developers

The files are generated: `python scripts/make_editor_support.py` writes them, `--check` tells whether they are out of date (a test does the same). See [the architecture](../technical/architecture.md).
