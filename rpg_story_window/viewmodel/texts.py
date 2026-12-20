"""Editing text: one page, several files, and find and replace over the whole project."""
from __future__ import annotations

from __future__ import annotations

import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from rpg_story_adjuster import explore, report, textsearch
from rpg_story_adjuster.apply import (ApplyError, NothingToApply, apply_text_plan)
from rpg_story_adjuster.checktext import TextCheckError
from rpg_story_adjuster.model import COMMANDS
from rpg_story_adjuster.printer import list_owner, print_file
from rpg_story_adjuster.printout import text_name
from rpg_story_adjuster.project import (ProjectError, data_folder)
from rpg_story_adjuster.project import report as say
from rpg_story_adjuster.textplan import make_text_plan

from .outcome import Outcome, _BACKUP_TROUBLE, short_files
from .tree import Loaded, map_label


# --------------------------------------------------------------------------------------------
# editing the text of one page: preview, apply (the text machinery of `apply-text`; Undo is the same Undo)
# --------------------------------------------------------------------------------------------

class PageText:
    """The text of one page, event or file to edit: what `print` writes for it, with its base line. `text` is made
    when it is first asked for (a whole file takes a moment to print, and a row is selected far more often than its
    text is edited)."""

    def __init__(self, title: str, file: str, text, scope: str = "page"):
        self.title = title                   # "Map014.json · event 3 (Innkeeper) · page 1"
        self.file = file                     # "Map014.json"
        self.scope = scope                   # what the text holds: "page", "event" (all its pages) or "file" (all of it)
        self._text = text                    # the text, or a function that makes it

    @property
    def text(self) -> str:
        if callable(self._text):
            self._text = self._text()
        return self._text

    def __eq__(self, other) -> bool:
        return isinstance(other, PageText) and (self.title, self.file, self.scope, self.text) == (
            other.title, other.file, other.scope, other.text)

    __hash__ = None


def page_text(loaded: Loaded, node: explore.Node) -> PageText | None:
    """The editable text of the page a node belongs to, or None (a file, an event with several pages, a file
    the tool could not read). It is made from what the window has read, like the text pane."""
    cl = explore.list_of(loaded.walk, node)
    if cl is None or cl.kind != COMMANDS or cl.file not in loaded.files:
        return None
    event, _name, page = list_owner(cl.file, loaded.files[cl.file], cl)
    return PageText(cl.label, cl.file, print_file(cl.file, loaded.files[cl.file], event, page))


def text_to_edit(loaded: Loaded, node: explore.Node) -> PageText | None:
    """The text to edit for the row that is selected: a page, all the pages of an event, or a whole file (every
    event of it). The same text `print` writes, with its base line, so it is checked, previewed and applied like a
    page's. None for a row that has no text to edit (a command inside a page is part of its page's text)."""
    if node.kind == explore.FILE and node.file in loaded.files:
        return PageText(f"{node.file} \u00b7 all of the file", node.file, lambda: print_file(node.file, loaded.files[node.file]), "file")
    if node.kind == explore.OWNER and node.children and node.file in loaded.files:
        event = node.number
        return PageText(f"{node.file} \u00b7 {node.title} \u00b7 {len(node.children)} page{'s' if len(node.children) != 1 else ''}", node.file,
                        lambda: print_file(node.file, loaded.files[node.file], event), "event")
    return page_text(loaded, node)


def files_with_text(loaded: Loaded) -> list:
    """What the person can pick from to edit several files at once: [(file name, a few words about it)], in the
    order of the tree."""
    return [(node.file, (f"{where} — " if (where := map_label(loaded.maps, node.file)) else "") + node.summary)
            for node in loaded.tree if node.kind == explore.FILE]


def texts_of_files(loaded: Loaded, names) -> list:
    """The text to edit of each named file (all of it), in the order asked; a name the project does not have is
    left out."""
    wanted = list(dict.fromkeys(names))
    nodes = {node.file: node for node in loaded.tree if node.kind == explore.FILE}
    return [text_to_edit(loaded, nodes[name]) for name in wanted if name in nodes]


def printed_texts(loaded: Loaded, progress: Callable | None = None) -> dict:
    """The printed text of every file that has event commands, as {file name: text}, in the order of the tree: what a
    search and replace across the project looks through."""
    names = [name for name, _ in files_with_text(loaded)]
    say(progress, "Printing the text of the project")
    return {text.file: text.text for text in texts_of_files(loaded, names)}


@dataclass(frozen=True)
class SearchRequest:
    """What the person asked a search and replace to do. `skip` holds the `Match.key` of the places left unticked."""
    needle: str
    replacement: str = ""
    match_case: bool = False
    whole_word: bool = False
    everywhere: bool = False
    skip: frozenset = frozenset()

    @property
    def criteria(self) -> tuple:
        """What decides which places match (not what they are replaced by)."""
        return (self.needle, self.match_case, self.whole_word, self.everywhere)


def search_texts(texts: dict, request: SearchRequest) -> textsearch.Search:
    """Where the word is. Raises ValueError (with a sentence for the person) when it cannot search."""
    return textsearch.find(texts, request.needle, request.match_case, request.whole_word, request.everywhere)


def replaced_texts(texts: dict, request: SearchRequest) -> dict:
    """The files that the request changes, as {file name: new text}. Raises ProjectError when there is nothing to
    change or the replacement cannot be used."""
    try:
        replaced = textsearch.replace(texts, request.needle, request.replacement, request.match_case,
                                      request.whole_word, request.everywhere, request.skip)
    except ValueError as e:
        raise ProjectError(str(e)) from None
    changed = {file: text for file, text in replaced.items() if text != texts[file]}      # "a" -> "a" changes nothing
    if not changed:
        raise ProjectError("Nothing would change: either no place is ticked or the replacement is the same as the text.")
    return changed


def replace_summary(texts: dict, request: SearchRequest, plan) -> tuple:
    """Lines for the top of a find-and-replace preview: what was asked, the places ticked, and what the checked plan
    says would really change (command lists and files), so the person can compare it with the diff below it, which
    hides the lines around a change. The second count comes from the plan, not from the words: the parser ignores
    some changes (a space before a command, a replacement equal to the text), and only the plan knows."""
    options = [name for name, on in (("match case", request.match_case), ("whole word", request.whole_word),
                                     ("also names and choices", request.everywhere)) if on]
    asked = f'Find and replace: "{request.needle}" -> "{request.replacement}"' + (f" ({', '.join(options)})" if options else "")
    ticked: dict = {}
    for match in textsearch.find(texts, request.needle, request.match_case, request.whole_word,
                                 request.everywhere).matches:
        if match.key not in request.skip:
            ticked[match.file] = ticked.get(match.file, 0) + 1
    changing: dict = {}
    for change in plan.changes:
        changing[change.file] = changing.get(change.file, 0) + 1

    def count(n: int, word: str) -> str:
        return f"{n} {word}" if n == 1 else f"{n} {word}s"

    def listed(counts: dict) -> str:
        return short_files(f"{file} ({number})" for file, number in counts.items())
    lists = sum(changing.values())
    return (asked,
            f"Ticked: {count(sum(ticked.values()), 'place')} in {count(len(ticked), 'file')}: {listed(ticked)}.",
            f"Would really change: {count(lists, 'command list')} in {count(len(changing), 'file')}: {listed(changing)}.",
            "A place can leave its list as it was (the replacement is the same as the text, or only spacing that the "
            "program ignores changes). The diff below shows each change with a few lines around it.",
            "")


@dataclass(frozen=True)
class TextPreview:
    """What applying the edited text would do. It has the same fields as `Preview` where the dialog asks."""
    folder: Path
    plan: object                             # textplan.TextPlan
    lines: tuple
    can_apply: bool
    needs_confirmation: bool = False         # a warning never blocks (see the preview), so nothing to tick


def refuse_temp_inside(path: Path) -> None:
    """A preview writes nothing inside a game project, not even its temporary file: refuse when the system's
    temporary folder is inside it."""
    try:
        project = data_folder(path).resolve()
        scratch = Path(tempfile.gettempdir()).resolve()
    except (OSError, ProjectError):
        raise ProjectError("The game folder cannot be found any more, so it cannot be checked that the temporary "
                           "folder is outside it. Open the project again (File, Open project…). Your text is still "
                           "in the editor.") from None
    root = project.parent if project.name.lower() == "data" else project      # the game folder; a data-only folder is its own
    if root == scratch or root in scratch.parents:
        raise ProjectError("The computer's temporary folder is inside the game folder, and a preview does not write "
                           "there. Set the TEMP (or TMPDIR) folder to a place outside the game, or work on a copy "
                           "of the game, then try again. Your text is still in the editor.")


def preview_text_change(path, file: str, edited: str, progress: Callable | None = None) -> TextPreview:
    """Plan carrying the edited text of one file's page into the project. Changes nothing. The text is checked
    exactly as `plan-text` checks a file (it is written to a temporary file outside the project for that). May
    raise ProjectError (the folder is not a project)."""
    return preview_texts_change(path, {file: edited}, progress)


def preview_texts_change(path, texts: dict, progress: Callable | None = None) -> TextPreview:
    """The same for the text of several files at once ({file name: edited text}): one plan, so one Apply, one
    backup and one Undo. Changes nothing. May raise ProjectError."""
    say(progress, "Checking your text against the project")
    refuse_temp_inside(Path(path))
    try:
        with tempfile.TemporaryDirectory() as folder:
            targets = {}
            for file, edited in texts.items():
                targets[file] = Path(folder) / text_name(file)
                targets[file].write_text(edited, encoding="utf-8", newline="")

            def say_yours(line: str) -> str:
                for file, target in targets.items():
                    line = line.replace(str(target), "your text" if len(targets) == 1 else f"your text of {file}")
                return line
            try:
                plan = make_text_plan(Path(path), list(targets.values()))
            except TextCheckError as e:
                raise ProjectError(say_yours(str(e))) from None
            lines = tuple(say_yours(line) for line in report.render_text_plan(plan))
    except OSError as e:
        raise ProjectError(f"Your text could not be checked ({e.strerror or e}). Check that you may read the game "
                           "folder, that the temporary folder has room, and that no other program is holding the "
                           "files open, then try again. Your text is still in the editor.") from None
    return TextPreview(Path(path), plan, lines, plan.ok and bool(plan.changes))


def apply_text_change(preview: TextPreview, progress: Callable | None = None) -> Outcome:
    """Apply a text preview with `apply-text`'s own checks, backup and verification. Never raises."""
    try:
        result = apply_text_plan(preview.folder, preview.plan, progress=progress)
    except NothingToApply as e:
        return Outcome(False, (str(e),))
    except ProjectError as e:
        return Outcome(False, (str(e),))
    except ApplyError as e:
        return Outcome(False, tuple(str(e).splitlines()))
    except OSError as e:
        return Outcome(False, (_BACKUP_TROUBLE.format(error=e),))
    files = result["files"]
    lists = result["lists"]
    return Outcome(True, (
        f"Done: {lists} command {'list' if lists == 1 else 'lists'} changed in {len(files)} "
        f"{'file' if len(files) == 1 else 'files'} ({short_files(files)}).",
        "Checked after writing: no other file changed, every changed list says what your text said, and the "
        "changed files print and read back.",
        "Backup of the originals: " + str(result["folder"]),
        "To put everything back: Edit > Undo and backups."))
