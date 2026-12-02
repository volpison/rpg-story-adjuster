# Check that your project survives the tool

You can ask the tool to **check** a project before you trust it with anything. It reads every event list in your maps, common events and troops, turns each one into blocks (branches, choices, loops and so on), writes it back in memory, and compares the result with your file. **It never changes your project.**

You do not need this to find or renumber switches and variables. It is for the day you want to be sure the tool understands your project completely, and it is what the author runs on real games before each release.

## Run it

```
python -m rpg_story_adjuster check "C:\Games\MyProject"
```

Give the folder that contains `data`, or the `data` folder itself. A big project takes a few minutes (about two minutes for 70 MB of data); the tool says so when it starts.

## Read the answer

```
Checked 12 files: 501 command lists (2093 commands) and 193 movement routes. Nothing was changed.
  R1: pass  (each list is written the way the game writes it)
  R2: pass  (each command list becomes blocks and goes back exactly)
  R2b: pass  (replacing a list by itself leaves the file's bytes unchanged)
  Block shapes in this project: Conditional Branch x 43, ...
  Not in this project, so not exercised: Loop, Show Choices with When Cancel, ...
All gates pass.
```

* **R1** passes when every list in your files is written in the compact way RPG Maker MZ writes it. If your files were saved by another program in another layout, R1 fails for those lists. Nothing is wrong with your game; it only means that editing such a list later would rewrite that one list in the compact layout.
* **R2** passes when every command list becomes blocks and goes back to exactly what the file holds, including any extra keys that an editor plugin added. If it fails, the tool lists the places. Do not edit those lists with this version; send the lines so it can be fixed.
* **R2b** passes when replacing each list with its own rebuilt form leaves the file's bytes identical.
* **"Not understood, but kept exactly"** lists commands the tool does not know (usually from plugins) and lists whose structure it cannot describe. They are still kept exactly; they are only not turned into blocks.
* **"Not in this project, so not exercised"** is not a failure. It says which kinds of block your project never used, so the check could not test them on your data.

If a file cannot be read at all (it is not valid JSON, or a key appears twice), the check says so as a problem and the exit status is not zero.

The command ends with status 0 when everything passes, 1 when a gate fails or a file could not be read, and 2 when the folder is not a project.
