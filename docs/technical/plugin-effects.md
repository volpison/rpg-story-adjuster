# Design: a file that says what plugin commands do

**Status: a design, not built.** Nothing in this page exists in the code yet. It is written first so that the format can be argued about before it becomes a promise (a data format is a promise: see `CONVENTIONS.md` §3).

## The problem

The lint rules read the engine's own commands. A plugin command (`356` old style, `357` MZ style) is a black box: it might erase a picture, turn a switch off or play the saved music. So today the rules hedge:

* `autorun-never-ends` adds "It has N plugin commands, which the tool cannot read and which may end it."
* `music-not-restored` adds "It has N plugin commands, which the tool cannot read and which may play it again."
* The "Not looked at" part of the report says "N plugin commands were not read: one of them might erase a picture, turn a switch off or play the saved music".

On a large real game that note says 8,582 commands were not read. The `plugins` command shows they are only 22 kinds, and reading the help text of those plugins showed that most kinds cannot touch a switch, a variable, a picture's existence or the music. The hedge is true but too loud to be useful: a finding with "79 plugin commands which may play it again" reads as "who knows".

## What it would be

A small JSON file, written by the person who knows the project, that says per plugin command what it can touch. The tool cannot read plugin code and will not guess from names. The file is the person's claim, and the output says so when a verdict leans on it.

### Where it lives

Not inside the game folder: nothing writes to a game project except `apply`, and a file the tool made there would be a write. It is a file the person keeps next to their own notes and names on the command line:

```
python -m rpg_story_adjuster lint <data folder> --plugin-effects my-plugins.json
python -m rpg_story_adjuster plugins <data folder> --plugin-effects my-plugins.json
```

Without the option nothing changes: every plugin command stays "unknown", as today. (An automatic search for a file beside the project is left out of version 1: it is easy to add later and hard to take back.)

### The format (version 1)

```json
{
  "file_type": "rpg-story-adjuster-plugin-effects",
  "schema_version": 1,
  "min_reader_version": 1,
  "plugins": {
    "ExampleChoiceTools": {
      "commands": {
        "setChoiceState":   { "touches": [] },
        "resetChoiceState": { "touches": [] }
      }
    },
    "ExamplePictureTools": {
      "commands": {
        "eraseSpritesheet": { "touches": ["pictures"], "note": "erases only the sheet settings" },
        "*":                { "touches": ["pictures", "variables"] }
      }
    }
  }
}
```

* `touches` is a list from a **closed** vocabulary: `pictures` (shows, moves or erases a picture), `switches`, `variables` (writes one), `music` (plays, fades or saves/replays it), `common-events` (starts one), `scene` (leaves the map or ends the game). An empty list says "touches none of these". A command that is **not in the file, or has no `touches`, is unknown**, which is today's behaviour. `"*"` names every other command of that plugin.
* `note` is free text for the person; the tool shows it in `plugins --plugin NAME` and never reads it.
* Unknown fields are kept when the tool rewrites a file (it only writes a template, see below, and never rewrites a person's file). A file with a newer `schema_version` than the tool knows is refused with a plain message naming the version; a vocabulary word the tool does not know is an error that names the word and the command, not a silent "unknown".
* Plugin and command names are compared exactly, as the engine does.

`touches` says what the command **can** do, not what it usually does. The person who declares `[]` is saying "this command can never do any of these", which is why the vocabulary is coarse: it is a claim that can be checked by reading one plugin's help text.

## How the rules would use it

Only the hedges change; no rule starts or stops reporting because of the file.

| Rule | Today | With the file |
|---|---|---|
| `autorun-never-ends` | counts every plugin command as "may end it" | counts only commands that touch `switches`, `variables`, `scene` or `common-events`, or are unknown |
| `music-not-restored` | counts every plugin command as "may play it again" | counts only commands that touch `music` or are unknown |
| `pictures-partly-erased` | the "Not looked at" note only | a command that touches `pictures` or is unknown is named in the note |
| `switch-left-on` | the "Not looked at" note only | a command that touches `switches` or `variables` or is unknown is named |
| "Not looked at" | "N plugin commands were not read" | "N of M plugin commands are of unknown effect; K are declared (in your file) to touch nothing the rules look at" |

A finding that dropped a hedge because of the file ends with "(your plugin-effects file says the other plugin commands here do not touch this)", so a wrong declaration is visible in the place where it matters.

**What the file cannot do** (said plainly because it limits the value): no rule suppresses a finding on account of plugin commands today, so the file makes the hedges accurate; it does not remove findings. The first rule that could use a *positive* effect ("this command ends an autorun page", "this command plays the saved music") needs a richer vocabulary and is a later version, not this one.

## Making the file

Writing it by hand from a list of plugin names is tedious, so the `plugins` command would get one more option:

```
python -m rpg_story_adjuster plugins <data folder> --template my-plugins.json
```

It writes a file with every plugin and command the project calls, each with no `touches` (unknown), the `note` field holding the first line of the arguments seen, and nothing guessed. The person fills in the commands they have checked. The file is written where the person says (refused if that is inside the game folder, with a plain message), and an existing file is never overwritten.

## Pull requests, in this order

1. **Reader.** `plugineffects.py`: `parse_plugin_effects(text)` (pure, returns the effects or a plain error) and a small reader. Unit tests for a good file, a newer version, an unknown word, duplicates, a very large file. No behaviour change.
2. **Template and status.** `plugins --plugin-effects` shows what the file says per command; `plugins --template FILE` writes the starting file. User guide page.
3. **Rules.** `autorun`, `music` and the "Not looked at" note use the effects, with the "(your plugin-effects file says …)" sentence. User guide and decision log updated.
4. **Window.** Only after lint findings are rows in the window.

## Questions for the owner of the project

1. Is it worth building at all, given that it makes hedges accurate rather than removing findings? (Recommendation: yes for version 1, because the "Not looked at" count is the first thing a user sees and 8,582 is hard to act on, and because the format leaves room for the positive effects later. No if the hedges are not a nuisance in practice.)
2. Is a file named on the command line enough, or should a file beside the project be found automatically?
3. Is the coarse vocabulary right? The cheapest change now is adding a word; removing one later breaks files.

## Left out

* Reading plugin code or help text (not part of the data folder; the person reads it).
* A shared catalogue of well-known plugins: effects depend on the plugin version, and a wrong shared entry would be trusted by many.
* Per-argument rules (for example "erases the picture in argument `pictureId`").
* Guessing from a command's name (`erase…`, `clear…`).
