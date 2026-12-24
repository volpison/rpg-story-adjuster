# Look for forgotten things in your events

The **lint** command reads your events and points at places that look forgotten: a portrait that is shown and never hidden, a page that can never end. It is the kind of bug that shows up in play as "the portrait stays on the screen after the fight" or "the game froze after the scene".

**It never changes your project, and it never says "this is a bug".** It says "look here". A game can do things on purpose that look forgotten (a picture that is meant to stay), and the tool reads only the engine's own commands, so every list ends with what it could not look at.

## Run it

```
python -m rpg_story_adjuster lint "C:\Games\MyProject"
```

Give the folder that contains `data`, or the `data` folder itself. To see only one file, add `--file Map014.json` (every file is still read, so that a common event can be followed).

## What it looks for

**`picture-never-erased`**: a picture number is shown with Show Picture, and no command in the whole project erases that number (neither Erase Picture, nor a script line `$gameScreen.erasePicture(3)`). Once shown, it stays on the screen until the game is closed. This is the most general finding, so it also lists pictures that are meant to stay, such as a status panel.

**`pictures-partly-erased`**: one event page (or common event) shows several pictures and erases some of them, but not all. This is what a "delete all pictures" list looks like when it stops one short:

```
Map314.json · event 5 (PirateNinja_GrabScenes) · page 2
  shows pictures 64, 71, 73 and erases 64, 71, but nothing erases 73 (picture 73 is first
  shown at command 100). If this list is meant to clear the screen, it stops short.
```

A picture that a common event called from the page erases counts as erased. To keep the list short, only a list that **ends with an erase** and leaves **no more pictures than it erases** is reported: a list that ends by showing pictures is a setup (hiding them is another list's job), and a list that erases only a few of many is not a cleanup.

**`autorun-never-ends`**: an autorun page, or an autorun common event, with nothing in it that can make its own conditions false (it does not turn off its switch, set its variable, change its self switch, erase the event or move the player; a common event it calls counts as part of it, and so does a script that writes switches or variables). If the page has plugin commands, the message says how many: the tool cannot read them and one may end the page. An autorun page stops the player and every other event until it ends, so a page like this makes the game stop at it. A page also ends when the *next step of the scene* takes over: the engine runs the last page of an event whose conditions hold, so a page that turns on the switch (or sets the variable, or changes the party) that a later page of the same event needs is replaced by it, and is not reported. A page that starts another event of the same map with a script (`$gameMap.event(65).start()`) counts what that event does: if it turns the page's switch off, the page is not reported. A page that a later page of the event always overrides (the later page needs nothing more than this one) never starts either, and is not reported. An empty *map* page is never started by the engine and is not reported; an empty autorun *common event* is started, so it is. Erase Event and Control Self Switch do nothing in a common event that the game starts by itself (an autorun or parallel common event has no event of its own), so there they do not count; in a common event that a map page calls they act on the calling event and do count. On a map page, a self-switch write ends the page only when it turns the page's own self switch off (turning on the self switch that a later page needs is the hand-over described below).

**`switch-left-on`**: a parallel or autorun page needs a switch and never turns it off, while a *later* page of the same event does turn that switch off, but only under a stricter condition, for example "variable 97 is at least 1". While the stricter condition is not met, the first page keeps running and the switch stays on:

```
Map278.json · event 11 (PunkRookie_GrabScenes) · page 1
  runs while switch 2698 is on and never turns it off. Page 2 does turn it off, but only
  when variable 97 is at least 1. While that is not so, this page keeps running and the
  switch stays on. This page writes that variable from a value that is not known here; if
  it ends up too low, nothing turns the switch off.
```

Whether that really stops the game depends on whoever waits for the switch, which may be in another event or in a plugin. Check it in the playtest: press F9 and look at the switch and the variable at the moment the game stops.

**`music-not-restored`**: a list uses **Save BGM**, then **Play BGM** (other music) or **Fadeout BGM**, and nothing after that plays the saved music again (**Replay BGM**, in the list or in a common event it calls). The usual story: a scene saves the map's music, plays its own, and forgets to bring the map's music back, so the rest of the game is silent or has the wrong music:

```
Map012.json · event 4 (Scene) · page 1
  saves the music (command 3) and then plays other music (command 5), but nothing after that
  plays the saved music again. If the music is meant to come back, it does not.
```

It says nothing when the list leaves the scene after the change on every path (Transfer Player, Game Over, Return to Title: the next map or screen has its own music; an exit inside an `if` or a loop does not count, because the other path does not leave), when a script line after the save mentions the music (it may replay it), and when the save, the change and the replay are in different events (it looks inside one list and the common events it calls). A known false alarm: a game that saves the music in one helper (the start of a fight) and plays it back in another (the end of the fight). Each helper alone looks wrong. If a finding is the first half of such a pair, find the other half with `print` and a search for `replay bgm`, and it is fine. If the list has plugin commands after the save, the message says how many, because one of them may play the music again.

**`plugin-not-installed`**: an event calls a plugin command, but the plugin is not in the project's plugin list (`js\plugins.js`) or is switched off there. The game does nothing, and says nothing, for such a command (check first that the plugin does not register its commands under another name), so the effect it was meant to have never happens:

```
Map122.json · event 23 (Clock) · page 1
  calls the command smoothChangeAngle of the plugin OldRotation, which is not in the plugin
  list of the project (js/plugins.js), unless a plugin registers its commands under another name,
  so the game does nothing for it (3 times in this list). The effect it was meant to have never happens.
```

This one is much less of a guess than the others: the plugin list says which plugins the game loads, and the engine runs a command only for a loaded plugin. The usual causes are a plugin that was renamed or removed after the event was made. Before you change the event, make sure the plugin really is missing: a plugin registers its commands under a name written in its own code, which in a rare case is not its file name, so the check is a mismatch between the event and the plugin list, not a proof. In the RPG Maker editor, change the command to the plugin that is installed now, or install the plugin. The rule needs `js\plugins.js` (it is beside the `data` folder); if the tool cannot find it, the report says so under "Not looked at" and this rule says nothing. It checks only the plugin commands of RPG Maker MZ (the command with the plugin name, the command name and its settings). A plugin command in the old style (one line of text, the first word being the command) does not name its plugin, so it is not checked, and an empty result does not mean those were looked at. It cannot tell whether the command name exists in an installed plugin.

Findings that have exactly the same message, such as one scene template copied into many maps, are shown once with the list of places, so that one cause is not read twice.

## What it could not look at

The report ends with "Not looked at". It counts the **plugin commands** (the `plugins` command lists them: [See which plugin commands your game uses](list-plugin-commands.md)) (one of them might erase a picture or play the saved music, and the tool cannot tell which) and the **scripts that erase a picture by a number worked out while the game runs**. A finding that you can explain by one of those is not a bug. It follows an event that a script starts with a plain number (`$gameMap.event(65).start()`) and counts what that event does; an event started any other way (a number worked out by the script, a plugin command), or a switch that a plugin sets, is not followed. Which page of a started event is active at that moment depends on switches the tool does not know, so it counts what every page of that event does, and a finding may be hidden by a page that cannot run then. In the same way, when a page needs two things to hand over to a later page, the tool accepts each one on its own, even if they are made true on different branches of the page.

## What to do with a finding

Open the place in the window (the window shows the tree, and its search finds an event by name) and read the page. If it is a real mistake, fix it in RPG Maker MZ, or edit the page's text with **Edit text of this page…** in the window (see [Explore a project in a window](window.md)). Nothing is changed for you.
