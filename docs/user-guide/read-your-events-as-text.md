# Read your events as text

The tool can show the events of your project as plain text, one line per command, so you can read a conversation, a quest or a whole map from top to bottom without clicking through the editor. **It never changes your project.** The text is for reading (and searching with your text editor); changing the text does not change your game.

## Print one file

```
python -m rpg_story_adjuster print "C:\Games\MyProject" --file Map014.json
```

Give the folder that contains `data`, or the `data` folder itself. The text appears on the screen. Add `--event 3` to see only event 3 of that map, and `--page 2` to see only its second page (pages are counted from 1, as in the editor). `CommonEvents.json` and `Troops.json` work the same way: the number is the common event's or the troop's number.

Under each page (and each common event) the screen shows one line that says when it starts, for example `# starts: autorun; needs: switch 1823 is on`. The words are: action button, player touch, event touch, autorun or parallel, then the switches, variable (`at least`), self switch, item or actor the page needs, or `no condition` (only when the page really has none). A condition that is ticked but that the tool cannot read is not left out: the line says `a condition this tool cannot show`. A common event says `when called by an event, item or skill`, or the switch it waits for (`but no switch is chosen` when the file names none). This helps when you read a finding of `lint`. The line is only on the screen: the files written with `--out` do not have it.

A few characters (accents, some symbols) can look wrong in a Windows console. Printing to files, below, always writes them correctly.

## Print the whole project into a folder

```
python -m rpg_story_adjuster print "C:\Games\MyProject" --out "C:\Games\MyProject-text"
```

This writes one `.rpgsa` file for each data file (`Map014.rpgsa`, `CommonEvents.rpgsa`, ...). Open them with any text editor. Choose a folder **outside the project's `data` folder**; the tool refuses to write there. Printing again overwrites the `.rpgsa` files it wrote before and leaves any other file in that folder alone. A big project prints in about fifteen seconds. When it is done the tool says how many files it wrote and confirms that the project was not changed.

## Check the text after you edited it

You can edit the `.rpgsa` files in any text editor. Before the tool can ever use them, they have to be read back without a doubt, and this command tells you whether they can:

```
python -m rpg_story_adjuster check-text FOLDER_OR_FILE
```

Give it the folder you wrote with `print --out`, or one file. It needs no project and changes nothing. For every file it says `fine`, or where the first mistake is, in a form many editors and terminals can jump to:

```
Map014.rpgsa:21:7: this line is not a command the tool knows. Check the spelling ...
```

That is file, line, column, and what to do. Fix it and run the command again. The tool stops at the first mistake of each file, so a file with several needs several rounds. A text is accepted only if it is written the way the tool writes it (the [syntax page](../technical/syntax.md) lists the few freedoms: blank lines, `#` notes, any indentation). Save the files as **UTF-8 without BOM** (Notepad's "Save As" has the choice).

This command only checks that the text can be read. To see what your edits would change in the game, use `plan-text` (next section). Neither of them puts your edits into the game; `apply-text` does (below).

## Preview what your edits would change

```
python -m rpg_story_adjuster plan-text PROJECT FOLDER_OR_FILE
```

`PROJECT` is your game's folder (or its `data` folder); the second part is what you gave `check-text`. The tool reads the text and your project and shows which command lists your edits change, as the lines added (`+`) and removed (`-`), with a little around them:

```
Map014.json · event 7 (Innkeeper) · page 1: 1 added, 1 removed
      show text face="" index=0 background=window position=bottom speaker="Mia"
    -   |Welcome, traveller.|
    +   |Welcome, friend.|
```

**It changes nothing in your project.** It says so every time. If your text says exactly what the project already has, it says there is nothing to change.

The tool refuses (and says what to do) when:

* a file cannot be read back (the same line and column as `check-text`);
* **the text is old**: the events in the project are no longer the ones it was printed from, because the editor or another change saved something since. Applying it would undo that change, so print the file again and carry your edits over to the new text (a compare tool such as the one in VS Code helps). Moving a tile in the editor does not make a text old; changing a command does (renaming an event does not either, but the heading's name then no longer matches the project's, see the last point);
* the text has no `#! base` line (see below);
* the text has an event or page the project does not have, or an event whose name differs from the project's. This version changes commands **inside** events and pages that exist; it does not add, remove, rename or reorder them.

A text may hold only some events: cut the rest out of the file and work on one event. What the text leaves out is not touched, and never deleted.

The tool also warns (it does not stop) when your edit adds a use of a switch or variable number the game does not have (also in the Switch ON and OFF steps of a movement route), or a call to a common event the project does not have. It warns only about what is new in the list: a problem that was already there is not repeated. If the project's `CommonEvents.json` cannot be read or is not a JSON list, there are no common-event warnings.

## Put your edits into the game

```
python -m rpg_story_adjuster apply-text PROJECT FOLDER_OR_FILE
```

It does what `plan-text` shows, and then writes it. **Close the RPG Maker editor first, and work on a copy of the game the first time.** The steps, in this order:

1. It shows the same preview as `plan-text`. If the text is refused, **nothing is written**.
2. It makes a backup of every file it will change, in `data/.story-adjuster/backups/` (the same place as the other changes), and reads the backup back.
3. It changes only the command lists your text changed. The rest of each file stays byte for byte as it was, and files your text did not name are not touched.
4. It checks the result: no other file changed, every changed list says what your text said, and the changed files print and read back. If any check fails, or any write fails, **everything is put back from the backup** and the message says so.

If it works, it prints where the backup is and the command to put everything back:

```
python -m rpg_story_adjuster undo PROJECT
```

`undo` restores the files byte for byte, and refuses (changing nothing) if a file was changed after the apply, so it cannot erase your later work.

**After an apply, your text files are out of date** (the project changed), so applying them again is refused. Print again before the next edit. The same goes for changes you make in the RPG Maker editor: between a print and an apply, edit in the text or in the editor, not both.

If the text says what the project already has, it says so and writes nothing.

## The second line of every file

Every printed file starts with two lines: `#! rpg-story-text 1`, and `#! base sha256:...` (a long code). The second one is the tool's note of *which version of your events this text was printed from*. **Leave it as it is.** When the tool can put edited text back into your game, it will use that note to refuse text that is out of date (printed before the editor or another change altered the events), because applying old text would undo the newer changes. You can still check any text with `check-text`; a text without that line is fine to read but cannot be put into a project.

## How to read it

```
event 7 "Innkeeper"
  page 1
    show text face="Actor1" index=0 background=window position=bottom speaker="Mia"
      |Welcome, traveller. Rest here?|
    show choices ["Yes", "No"] cancel=1 default=0 position=right background=window
    when 0
      if gold >= 50
        change gold -= 50
        play se "Heal" volume=90 pitch=100 pan=0
        set switch 12 = ON
      else
        show text face="" index=0 background=window position=bottom speaker="Mia"
          |You cannot afford it.|
      end if
    when 1
    end choices
  end page
end event
```

* **Headings** (`event`, `page`, `common event`, `troop`) say where you are, with the numbers and names from the editor. Each ends with its own `end` line.
* **One command per line**, in the words of the editor: `set switch 12 = ON`, `set variable 5 += 1`, `call common event 80`, `wait 30`, `fade out screen`.
* **Blocks** open with their first line and close with an `end` line: `if ... else ... end if`, `loop ... end loop`, `show choices ... when 0 ... when 1 ... end choices`, a battle's `if win ... end battle`. The indentation only helps your eyes.
* **Messages** are between bars: `|Welcome, traveller. Rest here?|`. The text is exactly what the game shows, including its codes such as `\C[2]`. A space at the end of a line is kept, and the bars make it visible.
* **Numbers stay numbers.** A switch is `switch 12`, not its name; names live in the editor's Database and are not in the text yet.
* **Movement routes** are one block: `set movement route character=-1 ... end route`, with a line for every step. A **shop** is one block too: `shop purchase_only=false`, a line for each good, `end shop`.
* **`raw` lines** are commands the tool does not have words for yet. They are exact (the command's number and its settings), only not readable: `raw 9001 [1, "unknown"]`. The tool tells you how many it wrote. Commands from plugins that the tool does not know are written this way.
* **`@{...}` at the end of a line** is something an editor plugin added to that command (for example `"collapsed": true` for a folded block). It is kept so that nothing is lost.

## What it does not do (yet)

* It changes the commands **inside** existing events and pages. It does not add, remove, rename or reorder events or pages, and it does not change page conditions or anything outside the command lists (tiles, the Database).
* Event page conditions (the switch that makes a page run) are not in the text yet.
* Names from your Database (switches, variables, items, actors) are not shown yet.
