# Give a switch or variable a new number, and undo it

This is the command that **changes your project**. Use the preview first ([Preview giving a switch or variable a new number](preview-new-numbers.md)), and do the first real run on **a copy of your project**.

## Before you start

* **Close the RPG Maker MZ editor** (and the game). The editor keeps the project in memory and would overwrite the change the next time it saves. The tool refuses to write if a file changed after it read it, but it cannot see what the editor has open.
* Python 3.10 or newer.
* Run the preview (`plan`) and read it.

## Apply

```
python -m rpg_story_adjuster apply PROJECT --switch 10:47
```

The same pairs as the preview: `--switch 10:47`, `--variable 3:9`, several in one go, swaps included. The command shows the plan, then does this, in this order:

1. refuses if the plan cannot be applied (the new number is used, the game does not have it, and so on);
2. checks that no file changed since it was read, and stops if one did;
3. **makes a backup** of the original of every file it will change;
4. writes the files, changing only the numbers in the plan (every other byte stays exactly as it was);
5. **reads the project again and checks the result**: the files the plan did not name are unchanged, every old number lost its uses, and every new number holds exactly the uses that moved to it.

If anything fails in steps 4 or 5, the files are put back from the backup and the command says so. At the end it prints where the backup is.

### When it asks you to confirm

If the old number is also used in places this version cannot edit (a range of several numbers, a script, a message with `\V[n]`), or if the search had a hole (a file that could not be read, a command it does not know), the preview says so and `apply` stops. Run it again with `--confirm` to go ahead anyway. **The uses it could not edit keep the old number**, so the game may behave differently there; fix them by hand in the editor.

## Undo

```
python -m rpg_story_adjuster undo PROJECT
```

Puts back the files of the last apply (a renumbering, or an `apply-text` from [Read your events as text](read-your-events-as-text.md)), byte for byte, from its backup. Use `--operation ID` to pick another one (the ID is the name of the folder in the backups). Undo refuses, and changes nothing, when a file was **changed after the apply** (by you or by the editor), because restoring would erase that work. Then undo the later change first, or copy the file you want from the backup folder by hand.

## Where the backup is

In your project's `data` folder: `data/.story-adjuster/backups/<date-time>-<code>/`. It holds a copy of each changed file and a small `manifest.json`. It is kept after an undo.

The RPG Maker MZ editor ignores this folder. **Before you deploy or release the game, delete the `.story-adjuster` folder** (or leave it out of the release), so the backups do not ship with the game.

## If something goes wrong

* **"changed after the plan was made"**: the editor (or something else) saved a file. Close the editor and run the command again.
* **"Some files could NOT be put back"**: the rollback itself failed (a locked file, a full disk). The operation is marked `rollback-failed`: close the programs that hold the files, then run `undo PROJECT`; it finishes the job, unless you changed one of those files after the failure (then it refuses, to keep your work, and you copy the file from the backup by hand). Or copy **only the files the message names as failed** from the backup folder into `data` by hand. Do not copy the other backup files: they can be older than your current copies (a change you made before the run wrote them) and would overwrite your work. **If you changed a file yourself after the failure, save a copy of it first** (and merge your changes into the original afterwards), because copying the backup over it replaces it. If the message says the note for undo could not be saved either, undo may refuse: copy by hand as described.
* **"was changed after the operation"** (undo): see Undo above.
* **Undo stopped half way** because a later file was locked: it prints which files it put back. Close the program that holds the other file and run `undo` again; the files already restored are skipped.
* **"Another apply or undo is running"**: only one can run at a time, so two runs cannot overwrite each other's work. Wait for the other one. If none is running (a crash left it behind), delete the file `data/.story-adjuster/lock` and run again.
* A file locked by the game or the editor while applying: close them and run the command again; the files are put back first.
* **"changed while the change was being applied"**: something saved a file between two writes; the files are put back. Close the editor and run again.
