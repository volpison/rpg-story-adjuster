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

## What to do with it

* Look for `MISSING` and `OFF` first: those commands usually do nothing (for `MISSING`, check first that the plugin does not register its commands under another name). `lint` lists the places as `plugin-not-installed`.
* Look at the first rows: a plugin command that is used hundreds of times and changes pictures, music, switches or the player's place is the one to understand first.
* To know what a command really does, read the plugin's comment block at the top of `js\plugins\<Plugin>.js` (the lines `@command`, `@text`, `@desc`, `@arg`).
