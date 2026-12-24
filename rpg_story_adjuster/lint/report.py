"""What the lint returns (`Finding`, `LintReport`), what it could not look at, and the text of a report."""
from __future__ import annotations

from dataclasses import dataclass

from rpg_story_adjuster.lint.codes import PLUGIN_COMMAND, SCRIPT, SCRIPT_MORE
from rpg_story_adjuster.lint.scripts import _ERASE_CALL, _WRITTEN_NUMBER, _script_text


RULES = {
    "picture-never-erased": "a picture is shown, and nothing in the project erases it",
    "pictures-partly-erased": "a list shows several pictures and erases some of them, but not all",
    "autorun-never-ends": "an autorun page with nothing that can end it",
    "switch-left-on": "a page keeps a switch on that only a later, stricter page turns off",
    "plugin-not-installed": "an event calls a plugin command, but that plugin is not installed or is switched off",
    "music-not-restored": "a list saves the music, changes it, and nothing plays the saved music again",
}


@dataclass(frozen=True)
class Finding:
    rule: str
    file: str
    where: str                  # for people: "Map001.json · event 3 (Innkeeper) · page 1"
    path: tuple                 # where the list (or the page) sits in its file
    message: str                # plain words: what was found and why it may matter


@dataclass(frozen=True)
class LintReport:
    findings: tuple = ()
    pages: int = 0              # command lists looked at
    not_checked: tuple = ()     # plain sentences: what the rules could not look at


def _not_checked(lists: list, plugin_list_known: bool = True) -> tuple:
    plugin = 0
    computed = 0
    for cl in lists:
        for record in cl.records:
            if record.code == PLUGIN_COMMAND:
                plugin += 1
            elif record.code in (SCRIPT, SCRIPT_MORE):
                text = _script_text(record)
                computed += sum(1 for m in _ERASE_CALL.finditer(text) if not _WRITTEN_NUMBER.fullmatch(m.group(1)))
    notes = []
    if plugin:
        notes.append(f"{plugin} plugin commands were not read: one of them might erase a picture, turn a switch "
                     "off or play the saved music, and the rules cannot see that.")
    if computed:
        notes.append(f"{computed} script lines erase a picture by a number that is worked out when the game runs, "
                     "so which picture they erase is not known.")
    if not plugin_list_known:
        notes.append("The plugin list of the project (js/plugins.js, next to the data folder) was not found or could "
                     "not be read, so plugin commands of plugins that are not installed were not looked for.")
    notes.append("Only the events of the files given were looked at, and only the engine's own commands. An event "
                 "that a script starts with a plain number, $gameMap.event(65).start(), is followed; one started "
                 "any other way, or a switch that a plugin sets, is not.")
    return tuple(notes)


def render(report: LintReport, limit: int = 15) -> list:
    """The report as lines for the console. Findings with the same message are shown once, with their places; each
    rule shows its first `limit` messages and counts the rest."""
    lists = "1 command list" if report.pages == 1 else f"{report.pages} command lists"
    lines = [f"Looked at {lists}. These are places to look at, not proven bugs; nothing was changed."]
    if not report.findings:
        lines.append("Nothing to look at: no rule found anything.")
    for rule, meaning in RULES.items():
        found = [f for f in report.findings if f.rule == rule]
        if not found:
            continue
        groups: dict = {}
        for finding in found:
            groups.setdefault(finding.message, []).append(finding)
        lines.append("")
        lines.append(f"{rule}: {meaning} ({len(found)})")
        for message, same in list(groups.items())[:limit]:
            if len(same) == 1:
                lines.append(f"  {same[0].where}")
                lines.append(f"    {message}")
            else:
                lines.append(f"  The same finding in {len(same)} places:")
                lines.append(f"    {message}")
                lines.extend(f"    - {f.where}" for f in same[:limit])
                if len(same) > limit:
                    lines.append(f"    - ... and {len(same) - limit} more")
        if len(groups) > limit:
            lines.append(f"  ... and {len(groups) - limit} more different findings")
    if report.not_checked:
        lines.append("")
        lines.append("Not looked at:")
        lines.extend(f"  {note}" for note in report.not_checked)
    return lines
