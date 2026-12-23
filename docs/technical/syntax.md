# The readable text: syntax, version 1

This page fixes the text that the printer (phase 4) will produce and the parser (phase 5) will read. It is the decision the roadmap asks for "in its own pull request, from real lists". The rules it must obey are on [the pipeline page](pipeline.md#the-readable-text-the-dsl); this page says what they became. The choices marked **decided** were made by the author on 2026-12-02; the rest follow from them and from the data below, and are open to comment until the printer is built.

The text is a *view* of the command lists. Nothing here changes a project; reading the text back and writing it into a project is phase 5.

## What the real lists showed

Measured on two real games (12 files and 365 event files; 25,000 command lists, 880,000 commands). The games are not committed and their text is not quoted here.

* **79 different command codes occur.** The ten most frequent are Show Text lines, Show Text, Common Event, Conditional Branch (with its End), Control Switches, Wait, Play SE, Show Picture and Comment. A format that covers a dozen families well and prints everything else as `raw` covers almost all of a real project; the rest follows by frequency.
* **Dialogue lines are not clean text.** 17% of the second game's Show Text lines *end with a space* (word wrap), 11% contain a backslash message code such as `\C[2]` or `\V[3]`, and 320 lines *start like a command* (`if`, `show`, `end` ...). So a line cannot be quoted as JSON (every backslash would be doubled, 11% of the lines would be noise) and cannot be plain text after a prefix (an editor that trims trailing spaces would silently change 17% of the lines).
* **Comments and scripts have the same shape,** with leading spaces (indented code), empty lines (336 empty Script lines) and lines that start with `//` or `|`.
* **Plugin commands are common** (9,398 in the second game, 32 different parameter shapes for Plugin Command alone). Their parameters are an object whose keys differ per plugin.
* **An editor plugin adds keys to commands** (`"collapsed": true` on folded blocks, 831 times). The text must carry them or the edit would unfold the author's blocks.
* **Loops, Else, "When Cancel" and "If Lose" all occur** in some real game, so the block forms below were checked against real shapes, not only invented ones.

## The shape of a text file

```
#! rpg-story-text 1
file "Map014.json"
event 12 "EV012"
  page 1
    set switch 321 = OFF
    ...
  end page
end event
end file
```

* **One text file per data file** (decided): `Map014.json` becomes `Map014.rpgsa` (decided 2026-12-03: a name of its own, so that editors can recognise the files and switch on colours, folding and indentation; see the decision log). A map has `event N "name"` with `page N` inside; `CommonEvents.json` has `common event N "name"` with the commands directly; `Troops.json` has `troop N "name"` with pages. The file's own name and the numbers are in the headings so that the parser knows which list each block of text replaces. A project's data files that hold no event lists are not printed.
* **The first line** is `#! rpg-story-text 1`: the format name and its version. A text without it, or with a higher version, is refused.
* **The second line** is `#! base sha256:<64 hex digits>`: the fingerprint of the event logic (every command list of the data file, and nothing else) that the text was printed from. Leave it as it is. `apply-text` (planned) recomputes the fingerprint from the project and refuses a text whose base differs, because applying old text would silently undo whatever changed in the project since it was printed. The line is optional for reading: an older reader sees a comment and ignores it, and `check-text` accepts a text without it, but a text without a base cannot be applied. It is the only place besides the first line where `#!` means anything; a damaged base line (wrong length, upper case, other hash) is refused at line 2. A text printed for one event or page (`--event`) carries the base of the whole file. Added 2026-12-05 without a new version number: a text the printer wrote before is still valid and reads as "no base". One exception: from this date a **second line that starts with `#! base`** is reserved for this line, so a hand-written comment of that form on line 2 is refused as a damaged base (the printer never wrote comments, so no printed text is affected; write your own notes with a plain `#`).
* **One command per line.** Keywords are lowercase ASCII, in the words of the RPG Maker MZ editor. Indentation (two spaces in the canonical form) is cosmetic: the parser ignores leading whitespace on every line except inside a text line (below).
* **Blocks are closed with a keyword** (decided): `if ... else ... end if`, `loop ... end loop`, `show choices ... end choices`, `battle ... end battle`. This mirrors the editor's own "Branch End" lines, an empty body is just two keywords in a row, and nothing depends on tabs or spaces. A body's trailing empty line (code 0 in the file) is not written; the parser derives it.
* **Page conditions, move routes of the page and everything outside the command list are not part of the text** in version 1: only the command list of each page (or common event or troop page) is. They are untouched by a text edit.
* **Freedoms the parser allows:** blank lines; lines whose first non-blank character is `#` (comments, ignored; the printer writes none into saved text; the console `print` adds one under each page and common event heading, with its trigger and conditions, see `pagewords.py`); any indentation; LF or CRLF line ends; spaces after the last `|` of a text line. Everything else must be exactly what the printer would have written, and anything else is refused with its line and column.
* **Deterministic:** the same blocks always give the same text, byte for byte. The printer always writes LF.

## Words and numbers

* **Numbers** are decimal integers, with a leading `-` where the engine allows it. IDs are written as the engine stores them (`switch 321`), never as names from `System.json`; a name annotation may come later as a view-only option.
* **Strings** inside a command line are JSON strings (`"Narrator"`), with accents written as they are (not `é`) and `"` and `\` escaped, so any text survives.
* **Named values** (position, background, comparison, operator) are written as the editor's words (`bottom`, `window`, `<=`). If a stored number has no word (a value outside the engine's list, from a plugin), the number is written instead; a command whose shape the printer cannot read exactly is printed as `raw`.
* **Arguments are named, and every parameter is printed**, even when it equals MZ's default. The text never drops or invents a value.
* **The rule that keeps this honest:** a command is printed in its friendly form only if the parser would read that line back to exactly the same parameters. Anything else (a parameter of another type, a list of another length, an older MV shape) is printed as `raw`. So a project with odd commands still round-trips; it is only less pretty.

## Text lines (decided)

Show Text, Show Scrolling Text, Comment, Script and Plugin Command lines are written one per line between pipes, under the line that opens them:

```
show text face="" index=0 background=window position=bottom speaker="Narrator"
  |Hello, traveller. |
  |The \C[2]road\C[0] is long. |
  ||
comment
  |a note for the next writer|
script
  |var x = 1;|
  |    x += 1;|
```

* The text of a line is **everything between the first and the last `|` of the line**. It may contain pipes, spaces at both ends, backslashes and anything that looks like a command; none of it is read as syntax. An empty line is `||`.
* A trailing or leading space is therefore visible and cannot be lost by an editor that trims lines.
* A line is printed this way only if it is a string without line breaks or control characters. Otherwise the whole command prints as `raw` (none occurred in the two games).
* Lines that start with `|` after indentation always belong to the command above them; a `|` line with no such command is an error.

## The families, in order of frequency

Examples use values of the same shapes as the real lists, with invented text.

**Control Switches and Variables**

```
set switch 321 = OFF
set switch 10..12 = ON
set variable 74 = 0
set variable 72 = random 1..4
set variable 5 += variable 6
set variable 1301 = game data type=7 param1=2 param2=0
set variable 9 = script "$gameParty.gold()"
```

A range is `A..B`. The operators are `=`, `+=`, `-=`, `*=`, `/=`, `%=`. Game Data prints its three numbers by name until the printer gives the types words.

A line is printed this way only if it reads back to exactly the same parameters (whole numbers, not `1.0` or `true`); otherwise the command is `raw`. That covers a range whose end is below its start, a negative ID, an operator or operand type outside the table, a constant that is not a whole number, and a script that is not a string. A `script` operand is a JSON string, so quotes, backslashes and the text ` @{` inside it cannot be mistaken for the extra keys, which are read from the end of the command, not by searching the line.

**Conditional Branch, Loop, Break, Label, Jump, Common Event, Wait**

```
if switch 71 is OFF
  set variable 74 = 5
else
  call common event 80
end if
if variable 71 <= 0
  ...
end if
if script "$gameActors.actor(25).name() == \"A\""
  ...
end if
loop
  break loop
end loop
label "LoopStart"
jump to label "EndLoop"
wait 25
```

`else` is present only when the file has an Else. The comparisons are `==`, `>=`, `<=`, `>`, `<` and `!=`; the right side is a whole number (negative allowed) or `variable N`, so `if variable 4 == variable 6` compares two variables. A condition line is read back to exactly the same parameters or the opener is `raw` (an unknown comparison, a negative ID, a number that is not whole, a script that is not a string). Also with words: `if self switch "A" is ON`, `if character -1 faces up` (`down`, `left`, `right`, `up`; -1 is the player, 0 this event), `if gold >= 100` (`>=`, `<=`, `<`), `if has item 33` and `if button "ok" is pressed` (`pressed`, `triggered`, `repeated`). The other condition kinds (timer, actor, enemy, vehicle, weapon, armor, and so on) print as `raw` until they occur in real data; a `raw` opener keeps its block: see below.

**Show Choices**

```
show choices ["Yes", "No"] cancel=disallow default=1 position=right background=window
  when 0
    ...
  when 1
    ...
end choices
show choices ["A", "B"] cancel=branch default=0 position=right background=window
  when 0
  when 1
  when cancel
end choices
```

The words are the editor's: `cancel=disallow`, `cancel=branch` or the number of the choice that Cancel picks; `default=N` (`-1` for none); `position=left|middle|right`; `background=window|dim|transparent`. A Show Text line is `show text face="" index=0 background=window|dim|transparent position=top|middle|bottom speaker="..."`. A value outside the engine's list is written as its number. The older MV Show Text without a speaker is `raw` (its text lines still print as `|text|`).

**Comment and Script.** The word stands alone and every line of text, the command's own first line included, is a `|text|` line below it (the printer writes `comment` or `script`, the parser reads the first text line into the command and the others into its continuation lines). If any line cannot be a text line (a line break or control character inside it), or the parameters are not one string, the command is `raw` and its other lines keep the forms they have. Show Scrolling Text is `show scrolling text speed=2 no_fast=false` with its lines below. Label, Jump to Label, Common Event and Wait are as in the example above: a name is a JSON string, a Common Event ID or a frame count is a whole number of 0 or more.

`when N` is printed only if the file's name for that answer equals the choice text; otherwise the command is `raw`. `when cancel` exists only with `cancel=branch`.

**Battle Processing** (the branches exist only with escape or lose set)

```
battle troop=21 can_escape=false can_lose=false
battle troop=21 can_escape=true can_lose=true
  if win
  if escape
  if lose
end battle
```

**Plugin Command** (the arguments are an object; the editor's display lines follow as text lines)

```
plugin command "PluginName" "CommandName" "Label" {"index":2,"visible":true}
  |index = 2|
  |visible = true|
```

**Sounds and pictures** (words are the editor's; a number with no word is written as the number)

```
play bgm "Theme" volume=90 pitch=100 pan=0
play bgs "Rain" volume=60 pitch=100 pan=0
play me "Fanfare" volume=90 pitch=100 pan=0
play se "Push" volume=90 pitch=100 pan=0
fade out bgm 5
fade out bgs 5
save bgm
replay bgm
stop se
show picture 1 "Name" origin=upper_left designation=direct x=0 y=0 scale_x=100 scale_y=100 opacity=255 blend=normal
move picture 2 origin=center designation=variables x=3 y=4 scale_x=100 scale_y=100 opacity=255 blend=additive duration=30 wait=true easing=slow_start
erase picture 1
```

`origin` is `upper_left` or `center`; `designation` is `direct` or `variables` (then `x` and `y` are variable IDs); `blend` is `normal`, `additive`, `multiply` or `screen`; `easing` is `constant_speed`, `slow_start`, `slow_end` or `slow_start_and_end`. Move Picture is printed only in the MZ shape with its easing; the older MV shape (without it), or a Move Picture whose unused second parameter is not 0, is `raw`. A sound is printed only if it has exactly the keys `name`, `volume`, `pitch`, `pan` in that order, with whole numbers.

**Plugin Command.** The three strings are the plugin name, the command name and the label the editor shows; the object holds the arguments in the order of the file. Commands of another length (the older MV Plugin Command, code 356, has one string) stay `raw`.

**Screen, animations and moving the player**

```
fade out screen
fade in screen
tint screen [-255, -255, -255, 0] duration=60 wait=true
flash screen [255, 255, 255, 51] duration=33 wait=false
shake screen power=1 speed=1 duration=60 wait=false
show animation character=-1 animation=33 wait=true
show balloon character=0 balloon=8 wait=false
erase event
exit event processing
transfer player designation=direct map=6 x=44 y=40 direction=retain fade=black
```

The colour is the engine's `[red, green, blue, gray]` (or `[red, green, blue, intensity]` for flash) as four whole numbers. `character` is -1 for the player and 0 for this event. `designation=variables` means that `map`, `x` and `y` are variable IDs. `direction` is `retain`, `down`, `left`, `right` or `up`; `fade` is `black`, `white` or `none`.

**Changing the game's state**

```
change gold -= 9999999
change gold += variable 5
change items 96 -= 9999
change weapons 22 += 1 include_equipment=false
change armors 2 -= variable 4 include_equipment=true
set self switch "A" = ON
change transparency ON
name input actor=1 max=8
change name actor=36 name="an apple"
change actor images actor=1 character="Name" character_index=0 face="Face" face_index=3 battler=""
change party member actor=2 operation=add initialize=false
change save access enable          (also: menu access, encounter, formation access)
change battle background floor="battlebg1" wall=""
set event location character=0 designation=direct x=7 y=12 direction=retain
scroll map direction=right distance=5 speed=4 wait=false
rotate picture 17 speed=12
input number variable=2924 digits=2
select item variable=407 type=regular_item
open save screen
game over
return to title
battle troop=21 can_escape=true can_lose=false
```

The right-hand side of Change Gold, Items, Weapons and Armors is a whole number or `variable N`; the operator is `+=` or `-=`. `character` is -1 for the player and 0 for this event. `designation` for Set Event Location is `direct`, `variables` or `exchange` (then `x` is the other event's ID). A Battle Processing is `troop=N`, `variable=N` (the troop's ID is in that variable) or `random_encounter`; with an escape or lose branch it is a block with `if win`, `if escape`, `if lose` and `end battle`, without them it is one line. Item types are `regular_item`, `key_item`, `hidden_item_a` and `hidden_item_b`. The actor changes (311 to 318) are not written with words yet; Set Movement Route has its own block, below.

**Movement routes** (Set Movement Route, 205)

```
set movement route character=-1 repeat=false skippable=false wait=true
  turn down
  wait 30
  switch ON 5
  move down
  jump x=1 y=-2
  image "!$Boy" index=2
  play se "Push" volume=90 pitch=100 pan=0
  script "this.x += 1;"
end route
```

The route is written once. The editor also keeps a display copy of every route command in a Show-lines continuation (code 505); the text does not repeat them: the parser rebuilds them from the route, and the printer writes the route as text only if that rebuild gives back exactly the file's parameters and 505 lines (otherwise Set Movement Route stays `raw` with its `raw 505` lines). `character` is -1 for the player and 0 for this event.

The words are the editor's, one line per route command: `move down|left|right|up`, `move lower left|lower right|upper left|upper right`, `move random`, `move toward player`, `move away from player`, `step forward`, `step backward`, `turn down|left|right|up`, `turn right 90`, `turn left 90`, `turn 180`, `turn 90 random`, `turn random`, `turn toward player`, `turn away from player`, `jump x=N y=N`, `wait N`, `switch ON N`, `switch OFF N`, `speed N`, `frequency N`, `walking animation ON|OFF`, `stepping animation ON|OFF`, `direction fix ON|OFF`, `through ON|OFF`, `transparent ON|OFF`, `image "name" index=N`, `opacity N`, `blend normal|additive|multiply|screen`, `play se ...` (as the event command) and `script "..."`. The editor writes a route command as `{"code": 16, "indent": null}` (with `"parameters"` before `"indent"` when it has parameters). Files from other tools have `"indent": 0` (or another whole number) or no `indent` key; the line then ends with ` @indent=N` or ` @noindent` (`move left @indent=0`, `wait 3 @noindent`), and the editor's own shape has no suffix. A route command with no word, or whose object has any other shape, is written `raw` followed by the whole object as one line of JSON. A route whose object has its `list` key after the flags (some other tools write it so) has ` list_last` after the flags; any other order is `raw`.

**Shops** (Shop Processing, 302)

```
shop purchase_only=false
  item 41
  weapon 3 price=500
  armor 4
end shop
```

All the goods are listed in the block, the first one included (the editor keeps the first in the command and the others in display lines, code 605; the parser rebuilds them, as for movement routes). `item`, `weapon` or `armor` and the ID, with the standard price; `price=N` is a price of its own (`price=0` is free). A good the lines cannot say exactly (a type outside the three, a standard price that is not 0, a negative number) leaves the command and its lines `raw`.

**Folded blocks and other extra keys.** A key beyond code, indent and parameters is written as a JSON object at the end of the line, after `@`:

```
if switch 5 is ON @{"collapsed":true}
else @{"collapsed":true}
```

## raw

Anything the printer has no friendly form for prints as one line: the code, then the parameters as JSON, then any extra keys.

```
raw 9001 ["from a plugin", {"nested": [1, 2.5, null, true]}]
raw 111 [14, "x"] @{"collapsed":true}
```

* A `raw` line holds one command. Its indent is derived from where it is, like every other line.
* A `raw` command that opens a block in the table (a Conditional Branch whose condition kind has no words yet) is written with its block keywords as usual (`end if`); only its first line is `raw`.
* A command list that could not be lifted into blocks (it does not follow the table's block rules) is printed as a `raw list`, one record per line with its code, its stored indent and its parameters, and parses back to exactly the same records:

```
raw list
  111 0 [0, 1, 0]
  121 1 [1, 1, 0]
  0 1 []
end raw list
```

  A record whose keys are not exactly `code`, `indent`, `parameters` in that order (a missing `parameters`, another order) cannot be said as `CODE INDENT PARAMS`; its line is the record as one JSON object, `{"code":121,"parameters":[1],"indent":0}`, so that nothing is invented or reordered. A list is also printed as a `raw list` when any friendly or `raw` line could not read back exactly (an absent `parameters` key, a stored indent that is not where the structure puts it).
* A text line whose text cannot be on one line (a line break, a tab or another control character, U+2028, U+2029, U+0085, a lone surrogate) is printed as a `raw` line instead of `|text|`. In JSON strings, U+2028, U+2029 and U+0085 are written as `\uXXXX` and a lone surrogate as an escape, so the file is always valid UTF-8.

## Decisions and what was left out

* **Text lines between pipes (decided).** Left out: a JSON string per line (every backslash doubled; 11% of dialogue lines become noise) and a pipe-prefix with a visible end marker (a second symbol to learn, and it still needs rules for when to write it).
* **Closing keywords (decided).** Left out: indentation as structure (an editor changing tabs and spaces would silently change the meaning; empty bodies need a placeholder) and braces (foreign to people who think in the editor's words).
* **One text file per data file (decided).** Left out: one file per event (thousands of files for the second game) and one file for the whole project (a multi-megabyte file in which every edit looks like a change in one place).
* **No names from `System.json` in version 1.** They change when the database changes, and a text must not change when nothing in the lists did.
* **No comments written by the printer,** so that the text of a list is a function of the list alone.
* **Friendly form only when it reads back exactly.** The alternative, printing every command in friendly form and repairing odd ones on the way back, would break "never lose, never guess".

## What the parser refuses (version 1)

`parser.py` reads the text back. It accepts what the printer writes and the freedoms above, and refuses everything else with the line and column and a sentence that says what to do. No lists are returned for a text with any mistake in it. The rules, beyond the ones already stated:

* **The first line** is exactly the header (no blank line or byte order mark before it); a higher version is refused with "newer than this tool reads".
* **No spaces or tabs at the end of a line,** except after the last `|` of a text line. (Refusing is the safe choice: it can be relaxed later; a relaxed rule cannot be tightened without breaking texts.)
* **A friendly line is read and then said again;** it must be exactly the line the printer would write for what was read. `wait 05` is not `wait 5`. The same holds for every line of a movement route and a shop.
* **A `raw` line has a whole number other than 0 (a code below 0 is possible in a damaged file) and any JSON after it,** and only stands for what the printer left raw. `raw 412 []` where no `if` is open, `raw 401 [...]` below a command that has no such lines, and `raw 0 []` are refused. JSON keys must not repeat, `NaN` and `Infinity` are not JSON, and a number too large to be a number (`1e999`) is refused. A `raw` line for something that has words is refused with the words to write (`raw 230 [30]` is `wait 30`; `raw 412 []` is `end if`; `raw 401 ["Hello"]` is `|Hello|`): the same value must not have two spellings. (Known gap: a `raw 108`, `raw 355`, `raw 205` or `raw 302` head whose lines the printer would have written with words is still accepted; it reads as the same records.)
* **Blocks are whole and in order.** `else` only inside an `if`, at most once; `when N` in order, one for each choice, `when cancel` only when the choices cancel by branch; `end ...` only for the block that is open, and only when every part it must have has been written. A block never closed is reported at its first line.
* **Text lines** need the command above them to be one that has them (`show text`, `script`, `comment`, a plugin command, or the same as `raw`); a `comment` or `script` with no text line is refused. A text line cannot hold a tab or other control character: write that line as `raw`.
* **Headings** match the file: `event` and `page` in a map, `troop` and `page` in `Troops.json`, `common event` in `CommonEvents.json`; page numbers grow; an event (or troop, or common event) appears once, with all its pages under one heading; every event has a page.
* **Extra keys** (` @{...}`) are a non-empty JSON object that does not use `code`, `indent` or `parameters`, and nothing follows it.
* **What the parser does not do:** it does not look at the project. Whether event 12 exists, or whether a heading's name is the project's, is for `apply-text` (Phase 5, next); the parser only says what the text says.

## What the printer pull requests must do with this page

1. Print only `raw` nodes first (every command, every list), with the header, headings and `raw list`; golden tests for the corpus.
2. Add one family at a time in the order above, each with a golden test taken from real shapes and a test that `print` never produces a friendly form that the table's shape check would refuse.
3. Keep this page in step: a change to the text of an existing form is a new version of the format (`#! rpg-story-text 2`), with the old version still readable.
