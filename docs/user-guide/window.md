# Explore a project in a window

The window shows your project as a tree, and for the thing you select it shows what the file really holds next to the readable text. Looking is read-only: opening, selecting, searching and finding never change your project. The only things that write are **Apply** in the change preview and putting a change back (**Edit → Undo and backups…**), and all ask first. **Apply** makes a backup of the files it changes and checks its own work; putting a change back restores the files from that backup and makes no new one ([Give a switch or variable a new number, and undo it](apply-and-undo.md)). **Work on a copy of your game first.** The tree is the same view as the `explore` command ([Explore a project as a tree](explore-your-project.md)), with a mouse.

## Install and start

The window needs one extra program, PySide6. The command line tools do not need it.

```
pip install PySide6
python -m rpg_story_window
python -m rpg_story_window "D:\Games\MyGame"
```

On Windows you can also double-click `Run window.bat`. Without a folder, use **File → Open project…** and pick the game folder or its `data` folder.

If PySide6 is missing, the program says so and how to install it.

## What you see

* **Left, the tree:** files, then events, then pages. Open a page to see its commands; blocks such as `if` or `show choices` open into the commands inside. A project with many maps opens quickly because the commands of a page are only read when you open it. The row of a map also says the map's **name** and **where it sits in the editor's map tree**, as RPG Maker MZ keeps them in `MapInfos.json`: `Map028.json  —  Campus › Campus_Night` is the map called Campus_Night inside the map called Campus. Select the row and the **Properties** box adds the map's name and path, its **parent map** (the map it sits in, as a file name such as `Map019.json (Campus)`, to find it in the tree) and **maps inside it** (in the editor's order). A map that has **no events** (often one that is only a folder for other maps in the editor, such as `Map031.json  —  \goodies`) has a row too, with the summary "no events, a folder for 3 maps"; select it and the Properties box says that it has no events and only serves as a folder. It has nothing under it and no text to edit, and the picker of several files does not list it. A map that has events but none whose commands could be read says "events, but no commands to show", never "no events"; if its file could not be read, the problems listed for the project say why, otherwise the Properties note says that none of its events has an event page with commands. A map that `MapInfos.json` lists but whose file is not in the data folder has a row saying "not in the data folder". This is only shown; the program never changes `MapInfos.json`. A project without that file, or a map it does not list, shows the file name alone, and so does a top-level map that has no name. A map with no name that sits under other maps shows its file name in the path (`Map032.json  —  Campus › Campus_Night › Map032`), so a search for the maps above it finds it.
* **Properties (top right):** what the selected row is, where it sits in the file, and how many records it has.
* **Records, as the file has them (bottom left):** the command list of the selected page, one record per line, exactly as the game's JSON file holds it.
* **Text, as print writes it (bottom right):** the same list as readable text.

Select a command and its records and its text lines are marked together, so you can see which lines of text come from which records. A row marked `[raw]` is a command the tool does not have words for yet; it is kept exactly as it is.

## Search the tree

The box above the tree keeps only the rows whose title has your text in it (a file name, a map's name or the name of a map above it, an event name, a page), together with the rows that lead to them. A row that matches shows everything inside it, but its pages stay closed until you open them. Commands are searched once their page has been opened. Nothing is searched while you type (a word such as "power" would otherwise show half the project at "p"): press **Enter**, or the **Search** button beside the box. Clear the box (the × in it, or erase the word) to see every row again. The rows that a search opened stay open; **View → Collapse all rows of the tree** closes every file and event again.

## Find where a switch or variable is used

Under the tree, choose **Switch** or **Variable**, then type its number or pick it by name, and press **Find where used** (or Enter). The names are the ones your game gives them in the editor (Database, System 1); the picker lists the named ones, and typing part of a name narrows the list. A number you type works whether it has a name or not. The list shows the places that `scan` finds, in the words of the `scan` command ([Find where a switch or variable is used](find-where-used.md)): which file, event, page and command, and whether the command sets it, reads it or tests it. Conditions that start an event page, scripts and message texts that name it, and ranges that contain it are in the same list.

**Click a row** and the tree opens that page and selects the command, with its records and its text lines marked as before. A use that is a page condition selects its page, and so does a step of a page's own movement route (the one set on the page itself, which is not a command): look at the page's movement route there. A use in a page that has no commands is not in the tree, and the bottom line says so.

Under the list, the window says what the search did not look at (for example plugin command arguments) and which files could not be read, as `scan` does. Opening another project clears the list.

## Give a switch or variable a new number

Choose the switch or variable as for Find where used, type the number you want it to have in the box **give it the number**, and press **Preview change…** (or Enter). The preview window shows the same plan as the `plan` command: every place that would change, ranges that would be split, uses that stay on the old number, and a note when the search was not complete. **Nothing is changed by the preview.**

* **Close without changing anything** leaves the project as it was.
* **Apply and change the project** is only available when the plan can be applied. If the plan leaves some uses on the old number, or was made from an incomplete search, you must first tick the box that says you have read this. If the new number is already used, the preview says so and Apply stays off.
* **Close RPG Maker MZ before applying.** It could overwrite the changed files when it saves. If a file changed after the preview (you saved in the editor, say), the change is refused and you preview again.

When it is applied, the window says how many numbers changed in which files, where the backup is, and that the check after writing passed; then it reads the project again, so the tree and the lists show what is on disk now. The rows you had open stay open and the row you had selected is selected again (after an Apply of a number or of text, and after an Undo or a put-back), so you are not taken back to the top. The rows are found by where they are (the file, the event, the page, and the place in the page where a command starts), not by their words. If that place no longer exists, the deepest row above it that still does is selected instead; if the change moved other commands into the place of the one you had selected, one of those is selected. If the check fails, the files are put back automatically and the window says so.

**Edit → Undo and backups…** (below the editing tools in the Edit menu, after a separator) lists every change this program made to the project, newest first: when, what (for example `switch 24 -> 900`, or `your text edit in Map001.json`) and its state (*Applied*, *Put back*, or a failed one). Select a change to read which files it changed and whether it can be put back now. When a change touched many files, the sentence names the first three and says how many more (*Map000.json, Map001.json, Map002.json and 99 more*), and **Show the files…** opens a small window with every file, one per line: type to narrow the list, or **Copy the names** to put them on the clipboard. The same short form is used in the list's *What* column and in the message after **Apply**. The last change that has not been put back yet is already selected, so **to undo the last change** you open this window and press **Put back this change…**; to go back further, select an older one first. If a later edit touched the files of that last change, it stays selected and the button is off: the text says why, and nothing older is picked for you. **Put back this change…** asks first, then restores the files of that change from the backup that was made when it was applied (putting back makes no new backup). A change cannot be put back while a later change or your own work has changed the same files again: the list says so in a sentence, and the later changes have to be put back first (nothing is ever overwritten silently). The list only reads; the checks that protect your files are made when you put a change back.

Editing the text of a page, of all the pages of an event, of a whole file, or of several files at once is described [below](#edit-the-text-of-a-page). Search and replace across the whole project is [described below](#find-and-replace-in-the-whole-project).

## Edit the text of a page

Select a page (or a common event, or a command inside one) in the tree. **Edit text of this page…** (above the text pane, and in the Edit menu) opens an editor with the page's text. Select an **event with several pages** and the same button says **Edit text of this event…**: all its pages are in one editor. Select a **file** (such as `Map020.json`) and it says **Edit text of this file…**: every event and page of the file is in one editor, so you can change a word everywhere in a map in one go (with **Edit in your own editor…**, your program's search and replace works across the whole map). Everything else is the same for the three: one preview, one Apply, one backup, one Undo. The text is the same text `print` writes: a header, a `#! base` line, the event and page headings, and the commands. Change the commands between `page` and `end page` (in `CommonEvents.json`, between `common event` and `end common event`; in `Troops.json`, a troop's pages work like a map's); leave the `#!` lines and the headings as they are. How the text reads is in [Read your events as text](read-your-events-as-text.md).

The editor colours the text (commands, blocks, numbers, names, the lines of dialogue and their `\C[2]` codes) and helps with the indentation: **Enter** keeps the indentation of the line above, goes two spaces deeper after a line that opens something (`if`, `loop`, `page`, `show text`, …), and puts `else`, `when` and `end …` back at the level of the line they belong to. **Tab** inserts spaces up to the next multiple of two (on selected lines it indents them), **Shift+Tab** takes two spaces off. The indentation is only for reading: the text is understood without it. The row above the editor, and the **View** menu, also choose how the text looks. All of it is remembered for the next time and is the same in the editor, the text pane and the preview:

- **Colours** — *like the desktop*, *light* or *dark*.
- **Wrap long lines** — long lines continue on the next row instead of scrolling sideways.
- **Line numbers** — numbers beside the text in the editor and the text pane (not in the preview: its rows are not lines of the page).
- **Font…** — a monospaced font and its size; *Use the system's font* goes back. **Ctrl + mouse wheel**, **Ctrl + plus** and **Ctrl + minus** make the text bigger or smaller, **Ctrl + 0** puts it back to the normal size.

The preview of a change (**Preview changes…**) colours each line it adds green and each line it takes away red, as a Git diff does, with the same colours for the command words as the editor. When a removed line is followed by an added line that is much like it (a number or a word was changed), the part that differs is marked in a stronger colour on both lines, so you see at once what changed inside the line. Lines that have little in common are only tinted as a whole. The colours are only for reading; what is written to the game is the same as before.

**Find in the text.** **Ctrl + F** (in the editor of one page, and in the tabs of several files) opens a find box under the text. Type a word and the first place after the cursor is selected, with a count ("2 of 5"). **Enter** or **Next** goes to the next place, **Shift + Enter** or **Previous** to the one before, and both go round at the ends of the text; **F3** and **Shift + F3** do the same from anywhere in the window. **Match case** and **Whole word** work as in *Find and replace in the whole project*. In the tabs of several files the box looks in the tab that is showing. **Esc** (wherever the focus is in the window) or **Close find** closes the box and puts you back in the text; with the box closed, Esc leaves the window as before. The count follows the text when you type, undo or load a saved text from your own editor. The box only selects: it never changes your text (to replace words in many files at once, use *Edit → Find and replace in the whole project…*). Unlike that search, it looks in everything you see in the editor, headings and `#` lines included.

**Edit in your own editor…** (in the same dialog) hands the text to the program you prefer, with its colours and plugins. The first time the window lists the editors it finds on your computer (Visual Studio Code, Notepad++, Notepad, gVim) and you pick one, or choose **Another program…** and find its `.exe` (a `.cmd` script will not do). The window remembers the choice, and **Edit → Choose your own editor…** changes it. The text is written to a temporary file outside your game, opened in that program, and while you edit there the window's own editor is read-only. Each time you save, the text appears in the window. When you are done, use **Preview changes…** as usual, or **Stop editing in your own editor** to go on typing in the window. The temporary file is deleted afterwards. Save as UTF-8; anything else is refused with a message and your text stays as it was.

* **Preview changes…** checks your text and shows what would change, as `plan-text` does, and writes nothing. A mistake is shown with its line and column, and you go back to the editor with your text as you typed it. If the project changed after the window read it (RPG Maker saved, or another change was applied), the preview says so. Copy your edited text if you want to keep it, close the editor, open the project again with **File → Open project…** (the window reads the project afresh only then), select the page again and redo your edit.
* **Apply and change the project** in that preview writes only the changed command lists, after a backup, then checks that no other file changed and that every changed list says what your text said. If anything is wrong, everything is put back.
* **Edit → Undo and backups…** puts the files back from the backup, as for a changed number (it says "your text edit in Map014.json").
* **Close** leaves the editor; if you changed the text it asks first.

Close RPG Maker MZ before applying, as for any change. It edits a page, all the pages of an event, or a whole file, and cannot add, remove or reorder events or pages.

### Several files at once

**Edit → Edit text of several files…** asks which files to edit (tick them; the file of the row you selected is ticked for you), then opens one window with a tab for each file. A tab with a dot has been changed. **Preview changes…** checks all the tabs together and shows every change in one preview; **Apply** writes them as one change with one backup, and **Edit → Undo and backups…** puts all of them back at once. If one tab has a mistake, nothing is written and you come back to the tabs with everything as you typed it; the message names the tab (*your text of Map020.json*). **Edit in your own editor…** (in the same window) writes every tab to its own scratch file and starts your program with all of them, so a program such as Visual Studio Code or Notepad++ shows them as tabs and its search and replace can work on all of them (Notepad shows only the first). Save a file there and its tab here is filled in; **Stop editing in your own editor** (or Preview) takes what was saved last. While your program has the files the tabs are read-only. A file you saved that is not UTF-8 text is named in a message, and the others still come back.

## Find and replace in the whole project

**Edit → Find and replace in the whole project…** looks for a word or phrase in the text of every event of the project (what the characters say, comments and script lines, the lines between `|` bars in the text view). Type it and press **Find**: every place is listed with its file, its event and page, its line, and the line itself. Each place has a tick. Untick the ones to leave alone (**Untick all** and **Tick all** help), type what to put instead in **Replace with** (leave it empty to remove the word), and press **Preview the replacement…**.

* **Match case** looks only for the same capitals; **Whole word** does not match a word inside a longer one (*Elsie* is not found in *Elsieville*).
* **Also in names, speakers and choices** adds the words of a command that are not text lines, such as the speaker of a message. The names of files, events, common events, troops and pages are never searched or changed.
* What you type is taken as it is: a `\c[4]` is the colour code, not something special, and nothing you type is a pattern. A replacement cannot have a line break.
* **Show in the tree** (or a double-click on a place) closes the window and selects the event and page of that place in the tree, so you can read it in context. Open **Find and replace in the whole project…** again and your search is back as you left it: the word, the options, what you had unticked. What is typed is kept even if you did not press Find; the unticked places are kept only while the word and options are the ones that made the list. If the box above the tree was hiding the place, it is cleared so you can see it. (It is all forgotten when the project is read again, for example after a change is applied, and when you close the window with an empty word.)
* If you change the word or an option after pressing Find, the list no longer fits and **Preview the replacement…** is disabled until you press **Find** again; changing only the replacement is fine. If the replacement is the same as the text, nothing would change and you are told so.
* If more than 5000 places match, only the first are listed and nothing can be replaced until you make the search narrower.

The preview starts with a summary of what you asked (the word, the replacement, the options) and how many places are ticked, in which files, and how many command lists in which files would really change, as the check found out (a place that already reads as the replacement, such as *Elsie* when you replace *elsie* with *Elsie*, or a change of spacing that the program ignores, leaves its list as it was), so you can compare it with the diff below it, which shows each change with a few lines around it. After that it shows every change in every file, exactly as for editing text: nothing is written until you press **Apply and change the project**. A mistake (for example a replacement that breaks a command, when you searched the names too) is explained and you return to the search as you left it. **Apply** is one change for all the files, with one backup, and **Edit → Undo and backups…** puts all of them back at once.

## While the window is working

Opening a big project, previewing, applying and undoing can take a while. A small window then says what is happening and names the file: *Reading Map012.json (40 of 362)*, *Making the plan…*, *Writing Map012.json (3 of 20)*, *Checking the result: searching for switch 44…*, with a bar and the seconds so far. It appears only when the work takes more than a moment. The window stays alive (you can move it), but the panes and menus are switched off until the work is done, so nothing else can be started in between. There is no Cancel button: stopping half-way through writing files is not something to offer; if anything goes wrong, the backup and the automatic put-back take care of it.

## When something is wrong

* *"Cannot open this project":* the folder has no `data` folder with the game's files. Pick the game folder or its `data` folder.
* *"There are no events with commands in this project yet":* the project has no event with a command. Add one in RPG Maker MZ, save, and open it again.
* A problem with one file (for example a file that is not valid JSON) is named in the line at the bottom of the window; the other files are still shown.

## Not in the window yet

Adding or removing events and pages is not built yet (see [the roadmap](../../ROADMAP.md)). The text editing of a page, an event or a whole file is described [above](#edit-the-text-of-a-page).
