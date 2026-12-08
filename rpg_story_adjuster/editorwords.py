"""The words of the readable text, for editors. Pure.

The files that colour `.rpgsa` text in an editor (a VS Code grammar, a Vim syntax file, indent rules) are
*generated* from this vocabulary by `scripts/make_editor_support.py`, so that they say what the printer and the
parser say. Where a word lives in a table of `forms.py`, `routes.py` or `shops.py` it is read from there, and a new
form added to a table is coloured after the next generation. The words that the printer writes as literals in code
(headings, block words, the commands without parameters) are listed here, and the tests print the corpus and read
the examples of `docs/technical/syntax.md` to fail when a printed line starts with a word that is not in this
vocabulary.

`vocabulary()` returns, all sorted and without duplicates:

  headings   the words that open or close the structure of a file (`file`, `event`, `page`, `end page` ...)
  blocks     the words that open, divide or close a block inside a command list (`if`, `else`, `end if` ...)
  flow       commands that steer the event (`loop`, `break loop`, `label`, `call common event` ...)
  commands   every other command, by the words it starts with (`set switch`, `show text`, `play bgm` ...)
  raw        the words of the lines the printer leaves raw (`raw`, `raw list`, `end raw list`)
  values     named values (`ON`, `true`, `bottom`, `upper_left` ...)
  words      the words inside a line that are not at its start (`is`, `variable`, `random`, `faces` ...)
  openers    first words of lines after which the next line is indented (for indent rules)
  closers    first words of lines that end an indented part (`end ...`)
  conditional_openers  {first word: the words one of which must be on the line} for a line that opens a block only then
  dividers   first words of lines that close the part above them and open a new one (`else`, `when` ...)
"""

from __future__ import annotations

from . import forms, routes, shops

_HEADINGS = ("file", "end file", "event", "end event", "common event", "end common event", "troop", "end troop",
             "page", "end page")
_RAW = ("raw", "raw list", "end raw list")

# printer.py: _SECTION_WORDS and _CLOSER_WORDS, and the openers of its blocks
_BLOCK_OPENERS = ("if", "loop", "show choices", shops.HEAD, routes.HEAD)
# a Battle Processing is a block (closed by `end battle`) only with an escape or lose branch; otherwise one line
_CONDITIONAL_OPENERS = {"battle": ("can_escape=true", "can_lose=true")}
_BLOCK_DIVIDERS = ("else", "when", "when cancel", "if win", "if escape", "if lose")
_BLOCK_CLOSERS = ("end if", "end loop", "end choices", "end battle", shops.END, routes.END)

# commands that steer the event
_FLOW = ("break loop", "call common event", "exit event processing", "jump to label", "label", "loop", "wait")

# commands that forms.py builds with its helpers (no table to read them from); the tests keep this list honest
_COMMANDS = ("comment", "game over", "open save screen", "replay bgm", "return to title", "save bgm", "script",
             "set self switch", "set switch", "set variable", "show scrolling text", "show text", "stop se",
             "erase event", "fade in screen", "fade out screen", "change transparency")

# words inside a line: conditions and operands (forms.py `if ...`, `set variable ... = ...`)
_WORDS = ("faces", "game data", "gold", "has item", "is", "random", "self switch", "button", "switch", "variable",
          "script", "player", "price")

_VALUES_FIXED = ("ON", "OFF", "true", "false", "pressed", "triggered", "repeated", "up", "down", "left", "right",
                 "include_equipment")


def vocabulary() -> dict:
    commands = set(_COMMANDS)
    commands.update(prefix for prefix, _ in forms._FORMS.values())
    commands.update(word for word, _, _ in forms._CHANGE.values())
    commands.update(_route_phrases())
    commands.update(shops._TYPES.values())               # the goods lines of a shop: `item 41`, `weapon 3 price=5`
    values = set(_VALUES_FIXED)
    for table in (forms._BACKGROUND, forms._TEXT_POSITION, forms._CHOICE_POSITION, forms._CANCEL, forms._FACING,
                  forms._BUTTON_STATE, forms._ORIGIN, forms._DESIGNATION, forms._BLEND, forms._EASING,
                  forms._DIRECTION, forms._FADE, forms._ON_OFF, forms._ENABLE, forms._ITEM_TYPE, forms._SCROLL,
                  forms._PARTY, shops._TYPES):
        values.update(table.values())
    for _, fields in forms._FORMS.values():
        for kind, _ in fields:
            if isinstance(kind, dict):
                values.update(kind.values())
    flow = set(_FLOW)
    commands -= flow
    blocks = set(_BLOCK_OPENERS) | set(_CONDITIONAL_OPENERS) | set(_BLOCK_DIVIDERS) | set(_BLOCK_CLOSERS)
    flow -= blocks
    commands -= blocks
    return {
        "headings": sorted(_HEADINGS),
        "blocks": sorted(blocks),
        "flow": sorted(flow),
        "commands": sorted(commands),
        "raw": sorted(_RAW),
        "values": sorted(values),
        "words": sorted(_WORDS),
        "openers": sorted(set(_BLOCK_OPENERS) | set(_BLOCK_DIVIDERS) | {"file", "event", "common event", "troop",
                                                                         "page", "raw list"}),
        "closers": sorted(set(_BLOCK_CLOSERS) | {"end file", "end event", "end common event", "end troop",
                                                  "end page", "end raw list"}),
        "dividers": sorted(_BLOCK_DIVIDERS),
        "conditional_openers": {word: sorted(flags) for word, flags in sorted(_CONDITIONAL_OPENERS.items())},
    }


def _route_phrases() -> list:
    """The words a movement route command starts with. A trailing ON or OFF is a value, not part of the phrase."""
    phrases = [_strip_on_off(words) for words in routes._WORDS.values()]
    phrases += ["jump", "switch", "speed", "frequency", "image", "opacity", "blend", "play se", "script", "wait"]
    return phrases


def _strip_on_off(words: str) -> str:
    parts = words.split(" ")
    while len(parts) > 1 and parts[-1] in ("ON", "OFF"):
        parts.pop()
    return " ".join(parts)


def first_phrase(line: str, vocab: dict | None = None) -> str | None:
    """The longest word of the vocabulary that a printed line starts with (leading spaces ignored), or None. Used
    by the tests to prove that nothing the printer writes starts with an unknown word."""
    vocab = vocab or vocabulary()
    text = line.strip()
    best = None
    for group in ("headings", "blocks", "flow", "commands", "raw"):
        for phrase in vocab[group]:
            if (text == phrase or text.startswith(phrase + " ")) and (best is None or len(phrase) > len(best)):
                best = phrase
    return best
