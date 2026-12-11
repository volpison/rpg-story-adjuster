# Explore a project in a window

The window shows your project as a tree, and for the thing you select it shows what the file really holds next to the readable text. **It only reads: nothing in your project is ever changed.** It is the same view as the `explore` command ([Explore a project as a tree](explore-your-project.md)), with a mouse.

## Install and start

The window needs one extra program, PySide6. The command line tools do not need it.

```
pip install PySide6
python -m rpg_story_window
python -m rpg_story_window "D:\Games\MyGame"
```

On Windows you can also double-click `Run window.bat`. Without a folder, use **File → Open project…** and pick the game folder or its `data` folder.

If PySide6 is missing, the program says so and how to install it.

## What you see

* **Left, the tree:** files, then events, then pages. Open a page to see its commands; blocks such as `if` or `show choices` open into the commands inside. A project with many maps opens quickly because the commands of a page are only read when you open it.
* **Properties (top right):** what the selected row is, where it sits in the file, and how many records it has.
* **Records, as the file has them (bottom left):** the command list of the selected page, one record per line, exactly as the game's JSON file holds it.
* **Text, as print writes it (bottom right):** the same list as readable text.

Select a command and its records and its text lines are marked together, so you can see which lines of text come from which records. A row marked `[raw]` is a command the tool does not have words for yet; it is kept exactly as it is.

## When something is wrong

* *"Cannot open this project":* the folder has no `data` folder with the game's files. Pick the game folder or its `data` folder.
* *"There are no events with commands in this project yet":* the project has no event with a command. Add one in RPG Maker MZ, save, and open it again.
* A problem with one file (for example a file that is not valid JSON) is named in the line at the bottom of the window; the other files are still shown.

## Not in the window yet

Scan results, previews and applying changes are still the command line's job (see [the roadmap](../../ROADMAP.md)).
