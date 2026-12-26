# See which plugin commands your game uses

Many games call their plugins from events: zooming the screen, changing a choice, starting a minigame. The tool cannot tell what a plugin command does (that is in the plugin), so `lint` says "N plugin commands were not read". The **plugins** command shows what those commands are, so you can see which plugins matter before anything is guessed about them.

**It never changes your project.**

## Run it

```
python -m rpg_story_adjuster plugins "C:\Games\MyProject"
```

Give the folder that contains `data`, or the `data` folder itself. The answer is a table, the most used command first:

```
Looked at 23762 command lists: 8582 plugin commands of 163 different kinds. Nothing was changed.

  Times  Plugin  Status    Command  Arguments
    412  Zoom    on      Zoom     FramesToZoom, ZoomValue
```

* **Times**: how often an event calls it.
* **Plugin** and **Command**: the names as the events use them (the plugin's file name is `js\plugins\<Plugin>.js`).
* **Status** (shown when `js\plugins.js` is found, beside the `data` folder): `on`, `OFF` if the plugin is switched off in the plugin manager, or `MISSING` if the plugin name the event uses is not in the list at all. The game does nothing for a command of an `OFF` plugin, and in nearly every case for a `MISSING` one: a plugin can register its commands under a name that is not its file name, so check the name the plugin registers before you change an event. The lines at the end of the table name them.
* **Arguments**: the names of the settings the events give it.

Games made with an older style of plugin command (a line of text such as `ShowHud on`) get a second list, by the first word of the line.

## One plugin, with examples

```
python -m rpg_story_adjuster plugins "C:\Games\MyProject" --plugin Zoom
```

For each command of that plugin you get the arguments, one real example of the arguments as the game has them, and the first three places that use it. The name is case sensitive. This is the part to send when you want help with a plugin: the plugin's name, the commands, and an example of each.

## Say what the commands do: the plugin effects file

The tool cannot read plugin code, so for the lint rules every plugin command is "unknown". If you have read a plugin's help (the `@command` lines at the top of `js\plugins\<Plugin>.js`), you can write down what its commands can touch, in a small file. Today only `plugins` uses it (the `lint` rules will use it in a later step); it adds a **Touches** column:

```
python -m rpg_story_adjuster plugins "C:\Games\MyProject" --template starting-file.json
```

writes a starting file with every plugin command of the project and nothing declared. Open it and, for each command you have checked, add a `"touches"` list with any of `pictures`, `switches`, `variables`, `music`, `common-events`, `scene` (a command can show, move or erase a picture; write a switch or a variable; play, fade or save the music; start a common event; or leave the map or end the game). `"touches": []` means it touches none of those six things (a screen filter that only changes the look is `[]`). A command with no `"touches"` stays unknown; `"*"` as a command name stands for every command of that plugin you did not name. Only declare what the plugin's help tells you: a wrong `[]` is a claim the tool will trust.

The tool refuses to write the starting file inside the project folder (only `apply` writes there) and never overwrites a file. Then:

* `--plugin-effects my-file.json` uses that file, and only that one.
* Without the option, the tool uses `rpgsa-plugin-effects.json` in the project folder (the folder that holds `data` and `js`), if you copied it there. The first line of the output always says which file was read. **That folder is what you give to players**, so a file there ships with the game; keep it elsewhere and use `--plugin-effects` if you do not want that.
* `--no-plugin-effects` ignores the file for one run.

A file that is found but is broken, written for a newer version of the tool, or uses a word the tool does not know, stops the run with a message that says what to fix. It is never skipped quietly.

## What to do with it

* Look for `MISSING` and `OFF` first: those commands usually do nothing (for `MISSING`, check first that the plugin does not register its commands under another name). `lint` lists the places as `plugin-not-installed`.
* Look at the first rows: a plugin command that is used hundreds of times and changes pictures, music, switches or the player's place is the one to understand first.
* To know what a command really does, read the plugin's comment block at the top of `js\plugins\<Plugin>.js` (the lines `@command`, `@text`, `@desc`, `@arg`).
