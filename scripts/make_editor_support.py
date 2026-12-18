"""Write the editor support files for `.rpgsa` text (VS Code and Vim) from the words of the readable text.

The words come from `rpg_story_adjuster/editorwords.py`, which reads them from the same tables the printer and the
parser use, so the colours cannot drift from the format. To regenerate after a change to the format:

    python scripts/make_editor_support.py            # rewrite the files under editors/
    python scripts/make_editor_support.py --check    # exit 1 if they are out of date (the tests do this)

Standard library only; it reads and writes UTF-8 explicitly, with LF line ends.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rpg_story_adjuster import __version__  # noqa: E402
from rpg_story_adjuster.editorwords import vocabulary  # noqa: E402

EDITORS = ROOT / "editors"
_PLAIN = re.compile(r"[A-Za-z0-9_ ]+")

# the message codes of a Show Text line: \C[2] \V[3] \N[1] \P[1] \I[3] \FS[24] and the one-character ones
MESSAGE_CODE = r"\\(?:[A-Za-z]+\[[0-9]*\]|[{}$.|!<>^\\])"


def _alternation(phrases: list) -> str:
    """A regular expression that matches any of the phrases, the longest first."""
    for phrase in phrases:
        if not _PLAIN.fullmatch(phrase):
            raise ValueError(f"a word with characters that need escaping: {phrase!r}")
    return "|".join(sorted(phrases, key=lambda p: (-len(p), p)))


def _line_start(phrases: list) -> str:
    return rf"^(\s*)({_alternation(phrases)})(?=\s|$)"


def textmate(vocab: dict) -> dict:
    """The TextMate grammar (VS Code). Patterns are tried left to right; at one position the first listed wins."""
    control = vocab["headings"] + vocab["blocks"] + vocab["flow"]
    return {
        "$schema": "https://raw.githubusercontent.com/martinring/tmlanguage/master/tmlanguage.json",
        "name": "RPG Story Text",
        "scopeName": "source.rpgsa",
        "fileTypes": ["rpgsa"],
        "patterns": [{"include": "#header"}, {"include": "#comment"}, {"include": "#textline"},
                     {"include": "#control"}, {"include": "#raw"}, {"include": "#command"},
                     {"include": "#extras"}, {"include": "#line"}],
        "repository": {
            "header": {"name": "meta.preprocessor.rpgsa", "match": r"^\s*#!.*$"},
            "comment": {"name": "comment.line.number-sign.rpgsa", "match": r"^\s*#.*$"},
            "textline": {
                "match": r"^(\s*)(\|)(.*)(\|)(\s*)$",
                "captures": {"2": {"name": "meta.text-line.rpgsa"},
                             "3": {"name": "meta.text-line.rpgsa",
                                   "patterns": [{"name": "constant.character.escape.message-code.rpgsa",
                                                 "match": MESSAGE_CODE}]},
                             "4": {"name": "meta.text-line.rpgsa"}}},
            "control": {"match": _line_start(control), "captures": {"2": {"name": "keyword.control.rpgsa"}}},
            "raw": {"match": _line_start(vocab["raw"]), "captures": {"2": {"name": "keyword.other.raw.rpgsa"}}},
            "command": {"match": _line_start(vocab["commands"]),
                        "captures": {"2": {"name": "support.function.command.rpgsa"}}},
            "extras": {"match": r"(@)(\{.*\})\s*$",
                       "captures": {"1": {"name": "keyword.operator.extras.rpgsa"},
                                    "2": {"name": "meta.embedded.json.rpgsa", "patterns": [{"include": "source.json"}]}}},
            "line": {"patterns": [
                {"name": "string.quoted.double.rpgsa", "begin": '"', "end": '"',
                 "patterns": [{"name": "constant.character.escape.rpgsa", "match": r'\\(?:["\\/bfnrt]|u[0-9A-Fa-f]{4})'}]},
                {"match": r"(?<![\w-])([a-z][a-z0-9_]*)(=)", "captures": {
                    "1": {"name": "variable.parameter.rpgsa"}, "2": {"name": "keyword.operator.rpgsa"}}},
                {"name": "constant.language.rpgsa", "match": rf"(?<![\w-])(?:{_alternation(vocab['values'])})(?![\w-])"},
                {"name": "keyword.other.word.rpgsa", "match": rf"(?<![\w-])(?:{_alternation(vocab['words'])})(?![\w-])"},
                {"name": "constant.numeric.rpgsa", "match": r"(?<![\w.])-?[0-9]+(?![\w])"},
                {"name": "keyword.operator.rpgsa", "match": r"\.\.|==|>=|<=|!=|\+=|-=|\*=|/=|%=|=|<|>"},
                {"name": "punctuation.section.brackets.rpgsa", "match": r"[\[\]{}]"}]},
        },
    }


def language_configuration(vocab: dict) -> dict:
    """Comments, brackets and the indent rules (indent after an opener, outdent at a closer or a divider)."""
    plain = rf"(?:{_alternation(vocab['openers'])})(?:\s.*)?"
    conditional = [rf"{word}\s(?:(?!\s@\{{).)*\b(?:{'|'.join(flags)})\b.*" for word, flags in vocab["conditional_openers"].items()]
    increase = r"^\s*(?:" + "|".join([plain, *conditional]) + ")$"
    decrease = rf"^\s*(?:{_alternation(vocab['closers'] + vocab['dividers'])})(?:\s.*)?$"
    return {
        "comments": {"lineComment": "#"},
        "brackets": [["[", "]"], ["{", "}"]],
        "autoClosingPairs": [{"open": "[", "close": "]"}, {"open": "{", "close": "}"},
                             {"open": '"', "close": '"', "notIn": ["string"]}],
        "surroundingPairs": [["[", "]"], ["{", "}"], ['"', '"'], ["|", "|"]],
        "indentationRules": {"increaseIndentPattern": increase, "decreaseIndentPattern": decrease},
        "folding": {"offSide": True},
    }


def package_json() -> dict:
    return {
        "name": "rpg-story-text",
        "displayName": "RPG Story Text",
        "description": "Colours, comments and indent rules for .rpgsa files (readable RPG Maker MZ events), "
                       "from rpg-story-adjuster.",
        "version": __version__,
        "publisher": "rpg-story-adjuster",
        "private": True,
        "engines": {"vscode": "^1.60.0"},
        "categories": ["Programming Languages"],
        "contributes": {
            "languages": [{"id": "rpgsa", "aliases": ["RPG Story Text", "rpgsa"], "extensions": [".rpgsa"],
                           "configuration": "./language-configuration.json"}],
            "grammars": [{"language": "rpgsa", "scopeName": "source.rpgsa",
                          "path": "./syntaxes/rpgsa.tmLanguage.json",
                          # the text lines count as strings for editing (no quote closed inside them) without
                          # taking the colour a theme gives to strings
                          "tokenTypes": {"meta.text-line.rpgsa": "string"}}],
        },
    }


def _vim_words(phrases: list) -> str:
    """A Vim regular expression for the phrases (the longest first): `\\(a\\|b\\)`."""
    return r"\(" + r"\|".join(sorted(phrases, key=lambda p: (-len(p), p))) + r"\)"


def vim_syntax(vocab: dict) -> str:
    control = vocab["headings"] + vocab["blocks"] + vocab["flow"]
    for phrase in control + vocab["raw"] + vocab["commands"] + vocab["values"] + vocab["words"]:
        if not _PLAIN.fullmatch(phrase):
            raise ValueError(f"a word with characters that need escaping: {phrase!r}")
    lines = [
        '" Vim syntax for .rpgsa files (readable RPG Maker MZ events).',
        '" Generated by scripts/make_editor_support.py from rpg_story_adjuster/editorwords.py. Do not edit by hand.',
        "if exists('b:current_syntax')",
        "  finish",
        "endif",
        "",
        "syn case match",
        r"syn match rpgsaHeader /^\s*#!.*$/",
        r"syn match rpgsaComment /^\s*#\(!\)\@!.*$/",
        r"syn match rpgsaTextLine /^\s*|.*|\s*$/ contains=rpgsaPipe,rpgsaMessageCode",
        r"syn match rpgsaPipe /^\s*\zs|\|.\zs|\ze\s*$/ contained",
        r"syn match rpgsaMessageCode /\\\(\a\+\[\d*\]\|[{}$.|!<>^\\]\)/ contained",
        r'syn region rpgsaString start=/"/ skip=/\\./ end=/"/ oneline',
        r"syn match rpgsaKey /\<[a-z][a-z0-9_]*\ze=/",
        rf"syn match rpgsaValue /\<{_vim_words(vocab['values'])}\>/",
        rf"syn match rpgsaWord /\<{_vim_words(vocab['words'])}\>/",
        r"syn match rpgsaNumber /\(\w\)\@<!-\?\d\+\>/",
        r"syn match rpgsaOperator /\.\.\|==\|>=\|<=\|!=\|+=\|-=\|\*=\|\/=\|%=\|=\|<\|>/",
        r"syn match rpgsaExtras /@{.*}\s*$/",
        "\" the words that start a line come last: in Vim the later match wins, and `item` is also a value word",
        rf"syn match rpgsaControl /^\s*\zs{_vim_words(control)}\ze\(\s\|$\)/",
        rf"syn match rpgsaRaw /^\s*\zs{_vim_words(vocab['raw'])}\ze\(\s\|$\)/",
        rf"syn match rpgsaCommand /^\s*\zs{_vim_words(vocab['commands'])}\ze\(\s\|$\)/",
        "",
        "hi def link rpgsaHeader PreProc",
        "hi def link rpgsaComment Comment",
        "hi def link rpgsaTextLine String",
        "hi def link rpgsaPipe Delimiter",
        "hi def link rpgsaMessageCode SpecialChar",
        "hi def link rpgsaControl Statement",
        "hi def link rpgsaRaw Special",
        "hi def link rpgsaCommand Function",
        "hi def link rpgsaString String",
        "hi def link rpgsaKey Identifier",
        "hi def link rpgsaValue Constant",
        "hi def link rpgsaWord Keyword",
        "hi def link rpgsaNumber Number",
        "hi def link rpgsaOperator Operator",
        "hi def link rpgsaExtras Special",
        "",
        "let b:current_syntax = 'rpgsa'",
    ]
    return "\n".join(lines) + "\n"


def vim_ftdetect() -> str:
    return ("\" Generated by scripts/make_editor_support.py. Do not edit by hand.\n"
            "autocmd BufRead,BufNewFile *.rpgsa setfiletype rpgsa\n")


def vim_ftplugin() -> str:
    return "\n".join([
        '" Generated by scripts/make_editor_support.py. Do not edit by hand.',
        "if exists('b:did_ftplugin')",
        "  finish",
        "endif",
        "let b:did_ftplugin = 1",
        "setlocal commentstring=#\\ %s comments=:# formatoptions-=t",
        "setlocal expandtab shiftwidth=2 softtabstop=2 autoindent",
        "setlocal foldmethod=indent foldlevel=99",
        "let b:undo_ftplugin = 'setlocal commentstring< comments< formatoptions< expandtab< shiftwidth< "
        "softtabstop< autoindent< foldmethod< foldlevel<'",
    ]) + "\n"


def vim_indent(vocab: dict) -> str:
    increase = rf"^\s*{_vim_words(vocab['openers'])}\(\s\|$\)"
    for word, flags in vocab["conditional_openers"].items():
        increase += r"\|^\s*" + word + r"\s\%(\%(\s@{\)\@!.\)*\<\(" + r"\|".join(flags) + r"\)\>"
    keys = ",".join("0=" + phrase.replace(" ", "\\ ") for phrase in sorted(vocab["closers"] + vocab["dividers"]))
    decrease = rf"^\s*{_vim_words(vocab['closers'] + vocab['dividers'])}\(\s\|$\)"
    return "\n".join([
        '" Generated by scripts/make_editor_support.py. Do not edit by hand.',
        "if exists('b:did_indent')",
        "  finish",
        "endif",
        "let b:did_indent = 1",
        "setlocal indentexpr=GetRpgsaIndent()",
        f"setlocal indentkeys=o,O,{keys}",
        "let b:undo_indent = 'setlocal indentexpr< indentkeys<'",
        "if exists('*GetRpgsaIndent')",
        "  finish",
        "endif",
        "function! GetRpgsaIndent() abort",
        "  let l:prev = prevnonblank(v:lnum - 1)",
        "  if l:prev == 0",
        "    return 0",
        "  endif",
        "  let l:indent = indent(l:prev)",
        "  let l:before = getline(l:prev)",
        "  let l:now = getline(v:lnum)",
        f"  if l:before =~# '{increase}'",
        "    let l:indent += shiftwidth()",
        "  endif",
        f"  if l:now =~# '{decrease}'",
        "    let l:indent -= shiftwidth()",
        "  endif",
        "  return l:indent < 0 ? 0 : l:indent",
        "endfunction",
    ]) + "\n"


def readme() -> str:
    return ("# Editor support for `.rpgsa` files\n\n"
            "Generated files. Do not edit them by hand: run `python scripts/make_editor_support.py`.\n\n"
            "How to install them: see [Colour your events in an editor](../docs/user-guide/editor-support.md).\n\n"
            "* `vscode/`: a Visual Studio Code extension (colours, `#` comments, indent rules, folding).\n"
            "* `vim/`: a Vim and Neovim runtime folder (syntax, file type, indent, folding).\n")


def build() -> dict:
    """{path relative to editors/: text} of every generated file."""
    vocab = vocabulary()

    def dump(value) -> str:
        return json.dumps(value, indent=2, ensure_ascii=False) + "\n"

    return {
        "README.md": readme(),
        "vscode/package.json": dump(package_json()),
        "vscode/language-configuration.json": dump(language_configuration(vocab)),
        "vscode/syntaxes/rpgsa.tmLanguage.json": dump(textmate(vocab)),
        "vim/syntax/rpgsa.vim": vim_syntax(vocab),
        "vim/ftdetect/rpgsa.vim": vim_ftdetect(),
        "vim/ftplugin/rpgsa.vim": vim_ftplugin(),
        "vim/indent/rpgsa.vim": vim_indent(vocab),
    }


def main(argv: list) -> int:
    files = build()
    if "--check" in argv:
        stale = [name for name, text in files.items()
                 if not (EDITORS / name).is_file() or (EDITORS / name).read_text(encoding="utf-8") != text]
        if stale:
            print("The editor support files are out of date: " + ", ".join(stale) +
                  ". Run: python scripts/make_editor_support.py")
            return 1
        print("The editor support files are up to date.")
        return 0
    for name, text in files.items():
        path = EDITORS / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
    print(f"written {len(files)} files under editors/")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
