# Find where a switch or variable is used

You can ask: **where is switch 10 used?** (or variable 10). The answer lists every event command in your project that sets, reads or tests it. This only reads your project; it never changes anything.

## Before you start

* You need Python 3.10 or newer.
* Work on a copy of your project the first time. Nothing is written, but a copy costs nothing.
* The project folder is the one that contains the `data` folder (or give the `data` folder itself).

## Ask the question

Open a terminal in the tool's folder and run one of these (replace the folder and the number):

```
python -m rpg_story_adjuster scan "C:\Games\MyProject" --switch 10
python -m rpg_story_adjuster scan "C:\Games\MyProject" --variable 10
```

## Read the answer

```
Switch 24 is used in 2 places, in 1 file:

Map001.json
  event 1 (Airship event) · page 1 · command 11 · Control Switches: sets it
  event 3 (Door) · page 2 · command 4 · Conditional Branch: tests it

Looked at 2093 commands in 501 command lists.
Not searched, because they can hold an ID and are not read yet: ...
```

* Each line says **where** (file, event, page and the command's number in that page, counted as the RPG Maker MZ editor counts) and **what the command does** with it: *sets it*, *reads it* (for example as the amount in Control Variables, or the place Transfer Player goes to) or *tests it* (Conditional Branch).
* **A range:** Control Switches and Control Variables can change several IDs at once ("switches 10 to 15"). If your number is inside such a range, it is listed in its own section. When you give the number a new ID with `plan` and `apply`, such a range is split into several commands, so that only that ID moves (see [Preview new numbers](preview-new-numbers.md)).
* **What was not searched:** the last lines always say what the report did not look at. **No result is not proof that nothing uses the number**, as long as that list is not empty.

* **Scripts and messages:** a script that names the number (`$gameSwitches.value(10)`, `.setValue(10, ...)`) and a message that shows a variable (`\V[10]`) are listed in their own section. They are found by reading the text, and this version lists them but does not change them. A match inside a `//` comment or a quoted string says so, because it may not run. Core RPG Maker MZ has no text code for switches, so message text is searched for variables only.
* **Movement routes:** the "Switch ON" and "Switch OFF" steps of a Set Movement Route, of an event page's own movement, and scripts inside a route. They are listed with the other uses and say "step N" instead of "command N". Only these three kinds of step can hold a switch or a script; the other steps (moves, turns, speed ...) hold no ID.
* **Conditions and triggers:** the "Conditions" box of an event page (switch 1, switch 2, "variable is at least"), the switch of a troop page, the trigger switch of an autorun or parallel common event, and the switch condition of an enemy's action are listed in their own section, with the file and the page. A condition that is switched off in the editor keeps a leftover number (usually 1) that the game ignores, so it is not listed.
* **Numbers a script computes:** `$gameVariables.value(x)` or `value(10 + 1)` may or may not be the number you are looking for. They are listed apart and never counted as uses.

## What is not searched yet

This version reads the event commands that hold an ID in a fixed place. It does **not** yet look in:

* scripts that reach a switch or variable by another name (for example `var s = $gameSwitches; s.value(10)`);
* plugin commands;
* `\V[n]` in database text (item and skill descriptions, system messages).

Each of these is on the [roadmap](../../ROADMAP.md) and the report names the ones that apply to your project.

## If something goes wrong

* **"does not look like an RPG Maker MZ project"**: choose the folder that contains `data` (with `System.json` inside), or the `data` folder itself.
* **"Could not read: …"** lines: one file or entry could not be read (for example a file that is not valid JSON). It was skipped and the rest was searched. The line names the file and the place.
* **Strange characters instead of names**: your terminal cannot show some characters; the numbers and places are still right.
