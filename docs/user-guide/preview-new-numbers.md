# Preview giving a switch or variable a new number

You can ask: **what would happen if switch 10 became switch 47?** The tool shows every number in your project that would change. **This only shows a preview. It changes nothing in your project.** (Applying a change, with a backup and Undo, comes in a later version.)

## Before you start

* Read [Find where a switch or variable is used](find-where-used.md) first; the preview is built from the same search.
* Work on a copy of your project.

## Ask for the preview

```
python -m rpg_story_adjuster plan PROJECT --switch 10:47
```

`10:47` means "switch 10 becomes switch 47". Use `--variable 3:9` for variables. You can give several pairs in one go:

```
python -m rpg_story_adjuster plan PROJECT --switch 10:47 --switch 11:48 --variable 3:9
```

## Read the answer

```
Plan: switch 10 -> 47
This is a preview. Nothing in your project was changed.

4 places would change (5 numbers), in 2 files:

Map001.json
  event 1 (Airship event) · page 1 · command 11 · Control Switches: switch 10 -> 47
  event 3 (Door) · page 2 · condition · page condition (switch 1): switch 10 -> 47
```

* The first lines always say that nothing was changed.
* Each line says **where** and **what** would change. "Control Switches" with a range of one switch has two numbers (the first and the last), which is why the number count can be higher than the place count.
* **A range is split.** Control Switches and Control Variables can set several IDs at once ("switches 5 to 15"). If the number you move is inside such a range, the preview has a section "ranges of IDs would be split into several commands": that one command becomes several in the same place, for example `IDs 5 to 15 become 5 to 9, 47 (was 10), 11 to 15`. Every other ID of the range is still set, in the same order, with the same ON/OFF or the same operation, and the same indent. Only the moved ID gets the new number. In the editor you will see two or three commands where there was one.
* **Swaps and chains work:** `--switch 10:47 --switch 47:10` swaps two switches; `--switch 10:47 --switch 47:48` moves 47 out of the way first.

## When the preview says "cannot be applied"

The preview refuses, and says why, when:

* **the new number is already used** somewhere (a command, a condition, a range, a script or a message). Choose a free number. A number that your own plan moves away counts as free, except for uses this tool cannot edit (see below);
* **the game does not have that many switches or variables.** The game ignores a write above its last switch or variable, so the change would silently do nothing. Add more in the editor (Database, System 1) first;
* the same number appears twice, a number is changed to itself, a number is not a whole number from 1, or it is too large for the game to read.

The exit code is 1 when the plan cannot be applied, 2 for a mistake in the command, and 0 otherwise.

## When the search was not complete

If a data file could not be read (for example a map that is not valid JSON) or contains a command this version does not know, the preview says so under "The search behind this plan was not complete". Uses of the old number may be hiding there, so a plan like this will also ask you to confirm before it is applied.

## Movement routes

A "Switch ON" or "Switch OFF" step of a Set Movement Route is stored twice in the file: in the route, and again as the editor's own copy (a "Movement Route (continued)" line). The game only uses the route, but the preview lists both so that the editor still shows the new number after the change.

## Uses this tool cannot edit yet

Some uses of the old number are found but cannot be changed by editing one number. They are listed under their own headings, and **a plan that has them will ask you to confirm before it is applied** (a later version):

* a **range** that contains the old number and cannot be split safely; the line says why. This happens when a Control Variables range uses a random number or a script (the game draws or runs it once for the whole range, so one command per piece would give other values), or uses a variable as its value that the range itself sets, and, rarely, when its command list cannot be rebuilt;
* a **script** that names it (`$gameSwitches.value(10)`);
* a **message** that shows a variable (`\V[10]`).

Numbers that a script builds (`value(x)`) may or may not be the old one. They are listed with a note and are not checked.

## If something goes wrong

* **"is not OLD:NEW with two whole numbers"**: write the pair as `10:47`, with a colon and no spaces.
* **"does not look like an RPG Maker MZ project"**: choose the folder that contains `data` (with `System.json` inside), or the `data` folder itself.
