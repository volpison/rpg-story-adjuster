# Explore a project as a tree

`explore` shows what is in a project without reading JSON: the data files, the events in them, and their pages. It only reads; it never changes your game.

```
python -m rpg_story_adjuster explore PROJECT
```

```
Map001.json  (2 events, 12 records)
  event 1 (Innkeeper)  (2 pages, 10 records)
    page 1  (8 records)
    page 2  (2 records)
```

A "record" is one line of the event editor's command list, as the file stores it.

## Look inside a page

Choose a file, and an event or a page, and add `--commands`:

```
python -m rpg_story_adjuster explore PROJECT --file Map001.json --event 1 --page 1 --commands
```

```
page 1  (8 records)
  records 1-7 · text 1-7 · if variable 4 >= 10
    records 2 · text 2 · set variable 4 = game data type=0 param1=17 param2=0
    records 3-5 · text 3-6 · set movement route character=-1 repeat=false skippable=false wait=true
```

Each line says which **records** of the list the command is made of, and which **lines of the readable text** it is written as (the text that `print` writes, counted from the first line of that page). The commands inside an `if`, a choice or a loop are indented under it. A command marked `[raw]` is one the tool keeps exactly as the file has it but does not put in words yet.

Without `--file`, `--commands` is refused: a whole project has too many commands to list.

## Why this exists

It is the first part of the window that is planned: the window will show this same tree and, for the command you select, the records and the text lines side by side. Using it on the command line already tells you where a command sits before you scan, plan or edit.
