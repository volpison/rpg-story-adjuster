# Read your events as text

The tool can show the events of your project as plain text, one line per command, so you can read a conversation, a quest or a whole map from top to bottom without clicking through the editor. **It never changes your project.** The text is for reading (and searching with your text editor); changing the text does not change your game.

## Print one file

```
python -m rpg_story_adjuster print "C:\Games\MyProject" --file Map014.json
```

Give the folder that contains `data`, or the `data` folder itself. The text appears on the screen. Add `--event 3` to see only event 3 of that map, and `--page 2` to see only its second page (pages are counted from 1, as in the editor). `CommonEvents.json` and `Troops.json` work the same way: the number is the common event's or the troop's number.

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

This command only checks that the text can be read. It does **not** put your edits into the game yet.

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

* It does not put your edited text into your project (`check-text` only checks that it can be read). That comes later and will go through the same safe steps as the other changes: a plan, a backup and a check.
* Event page conditions (the switch that makes a page run) are not in the text yet.
* Names from your Database (switches, variables, items, actors) are not shown yet.
