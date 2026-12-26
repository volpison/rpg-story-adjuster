"""The command line. Thin: reads arguments, calls the library, prints. `scan`, `plan`, `check`, `print` and `check-text` change nothing in the project;
`apply` and `undo` are the only commands that write, and they do it through `apply.py`."""
from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

from rpg_story_adjuster import __version__
from rpg_story_adjuster.apply import ApplyError, NothingToApply, apply_plan, apply_text_plan, undo_operation
from rpg_story_adjuster.check import GATES, check_project
from rpg_story_adjuster.checktext import TextCheckError, check_text
from rpg_story_adjuster.plan import make_plan
from rpg_story_adjuster.printout import print_one, print_project
from rpg_story_adjuster import explore, lint, plugins
from rpg_story_adjuster.plugineffects import WORDS, EffectsError, read_plugin_effects
from rpg_story_adjuster.pluginlist import read_plugin_list
from rpg_story_adjuster.project import ProjectError, data_folder, load_files, read_snapshot, walk_project
from rpg_story_adjuster.report import render, render_plan, render_text_plan
from rpg_story_adjuster.scan import SWITCH, VARIABLE, scan
from rpg_story_adjuster.textplan import make_text_plan
from rpg_story_adjuster.walker import walk_files

_PLAIN_NUMBER = re.compile(r"[0-9]+")            # ASCII digits only: str.isdigit() accepts "\u00b2"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rpg_story_adjuster",
        description="Tools for the event logic of RPG Maker MZ projects. scan and plan change nothing; apply and undo "
                    "change your project, with a backup.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", metavar="command")
    scan_parser = sub.add_parser("scan", help="find where a switch or variable is used (read-only)")
    scan_parser.add_argument("project", help="the project folder (or its data folder)")
    which = scan_parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--switch", type=int, metavar="N", help="the switch number to look for")
    which.add_argument("--variable", type=int, metavar="N", help="the variable number to look for")
    plan_parser = sub.add_parser("plan", help="preview giving switches or variables new numbers (changes nothing)")
    plan_parser.add_argument("project", help="the project folder (or its data folder)")
    plan_parser.add_argument("--switch", action="append", default=[], metavar="OLD:NEW",
                             help="move a switch to a new number, e.g. 10:47 (can be repeated)")
    plan_parser.add_argument("--variable", action="append", default=[], metavar="OLD:NEW",
                             help="move a variable to a new number, e.g. 3:9 (can be repeated)")
    apply_parser = sub.add_parser("apply", help="give switches or variables new numbers, with a backup (close the "
                                  "RPG Maker editor first)")
    apply_parser.add_argument("project", help="the project folder (or its data folder)")
    apply_parser.add_argument("--switch", action="append", default=[], metavar="OLD:NEW",
                              help="move a switch to a new number, e.g. 10:47 (can be repeated)")
    apply_parser.add_argument("--variable", action="append", default=[], metavar="OLD:NEW",
                              help="move a variable to a new number, e.g. 3:9 (can be repeated)")
    apply_parser.add_argument("--confirm", action="store_true",
                              help="go ahead although some uses of the old numbers cannot be edited, or the "
                                   "search was not complete (the plan says which)")
    check_parser = sub.add_parser("check", help="test that every command list of the project survives being read as "
                                  "blocks and written back exactly (read-only)")
    check_parser.add_argument("project", help="the project folder (or its data folder)")
    print_parser = sub.add_parser("print", help="show the events of a project as readable text, to the console or to "
                                  "a folder of .rpgsa files (read-only)")
    print_parser.add_argument("project", help="the project folder (or its data folder)")
    print_parser.add_argument("--file", metavar="NAME", help="only this data file, for example Map014.json")
    print_parser.add_argument("--event", type=int, metavar="N", help="only this event (or common event, or troop) "
                              "of --file, for reading on the console")
    print_parser.add_argument("--page", type=int, metavar="N", help="only this page (counted from 1) of --event")
    print_parser.add_argument("--out", metavar="FOLDER", help="write one .rpgsa file per data file into this folder "
                              "(it must be outside the game's data folder); needed for a whole project")
    explore_parser = sub.add_parser("explore", help="show a project as a tree of files, events and pages; with "
                                    "--commands, the commands of the chosen pages with the records and the text "
                                    "lines each one is made of (read-only)")
    explore_parser.add_argument("project", help="the project folder (or its data folder)")
    explore_parser.add_argument("--file", metavar="NAME", help="only this data file, for example Map014.json")
    explore_parser.add_argument("--event", type=int, metavar="N", help="only this event (or common event, or troop) "
                                "of --file")
    explore_parser.add_argument("--page", type=int, metavar="N", help="only this page (counted from 1) of --event")
    explore_parser.add_argument("--commands", action="store_true", help="also list the commands of the chosen pages "
                                "(choose a file, an event or a page: a whole project is long)")
    lint_parser = sub.add_parser("lint", help="look for forgotten things in the events: pictures that are never erased, "
                                 "pages that cannot end (read-only)")
    lint_parser.add_argument("project", help="the project folder (or its data folder)")
    lint_parser.add_argument("--file", metavar="NAME", help="only the findings in this data file, for example "
                             "Map014.json (every file is still read, so that a common event can be followed)")
    plugins_parser = sub.add_parser("plugins", help="list the plugin commands a project uses and how often (read-only)")
    plugins_parser.add_argument("project", help="the project folder (or its data folder)")
    plugins_parser.add_argument("--plugin", metavar="NAME", help="only this plugin, with an example of each of its "
                                "commands and where they are used (the name is case sensitive)")
    effects_group = plugins_parser.add_mutually_exclusive_group()
    effects_group.add_argument("--plugin-effects", metavar="FILE", help="the plugin effects file to use (without "
                               "this, rpgsa-plugin-effects.json in the project folder is used when it is there)")
    effects_group.add_argument("--no-plugin-effects", action="store_true", help="do not use a plugin effects file, "
                               "even one in the project folder")
    effects_group.add_argument("--template", metavar="FILE", help="write a starting plugin effects file with every "
                               "plugin command of the project (nothing declared yet); never overwrites a file and "
                               "is refused inside the project folder")
    text_parser = sub.add_parser("check-text", help="check that edited .rpgsa text files can be read back, and say "
                                 "where the first mistake of each is (read-only, needs no project)")
    text_parser.add_argument("path", nargs="+", help="a .rpgsa file, or a folder with .rpgsa files in it")
    plan_text_parser = sub.add_parser("plan-text", help="preview what edited .rpgsa text files would change in a "
                                      "project (changes nothing)")
    plan_text_parser.add_argument("project", help="the project folder (or its data folder)")
    plan_text_parser.add_argument("path", nargs="+", help="a .rpgsa file, or a folder with .rpgsa files in it")
    apply_text_parser = sub.add_parser("apply-text", help="put edited .rpgsa text into a project: shows the "
                                       "changes, makes a backup, checks the result, and can be undone")
    apply_text_parser.add_argument("project", help="the project folder (or its data folder)")
    apply_text_parser.add_argument("path", nargs="+", help="a .rpgsa file, or a folder with .rpgsa files in it")
    undo_parser = sub.add_parser("undo", help="put back the files of the last apply, from its backup")
    undo_parser.add_argument("project", help="the project folder (or its data folder)")
    undo_parser.add_argument("--operation", metavar="ID", help="undo this operation instead of the latest one")
    return parser


def _pairs(args) -> tuple:
    """The (kind, old, new) pairs of a plan command, or an error sentence."""
    pairs = []
    for kind, values in ((SWITCH, args.switch), (VARIABLE, args.variable)):
        for value in values:
            old, _, new = value.partition(":")
            try:
                if not (_PLAIN_NUMBER.fullmatch(old) and _PLAIN_NUMBER.fullmatch(new)):
                    raise ValueError(value)
                pairs.append((kind, int(old), int(new)))
            except ValueError:                                  # also a number with thousands of digits
                return None, f"{value!r} is not OLD:NEW with two whole numbers, for example 10:47."
    if not pairs:
        return None, "Give at least one --switch OLD:NEW or --variable OLD:NEW."
    return pairs, None


def main(argv: list | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):                 # a game's names may hold characters the console lacks
        try:
            stream.reconfigure(errors="replace")
        except (AttributeError, ValueError):
            pass
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 0
    if args.command == "plan":
        return _plan(args)
    if args.command == "apply":
        return _apply(args)
    if args.command == "undo":
        return _undo(args)
    if args.command == "check":
        return _check(args)
    if args.command == "print":
        return _print(args)
    if args.command == "explore":
        return _explore(args)
    if args.command == "lint":
        return _lint(args)
    if args.command == "plugins":
        return _plugins(args)
    if args.command == "check-text":
        return _check_text(args)
    if args.command == "plan-text":
        return _plan_text(args)
    if args.command == "apply-text":
        return _apply_text(args)
    kind, number = (SWITCH, args.switch) if args.switch is not None else (VARIABLE, args.variable)
    if number < 1:
        print("A switch or variable number starts at 1.", file=sys.stderr)
        return 2
    try:
        walk = walk_project(Path(args.project))
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    for line in render(scan(walk, kind, number)):
        print(line)
    return 0


def _plan(args) -> int:
    pairs, error = _pairs(args)
    if error:
        print(error, file=sys.stderr)
        return 2
    try:
        snapshot = read_snapshot(Path(args.project))
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    plan = make_plan(snapshot.walk, pairs, snapshot.limits, snapshot.signatures)
    for line in render_plan(plan):
        print(line)
    return 0 if plan.ok else 1


def _explore(args) -> int:
    if (args.event is not None or args.page is not None) and not args.file:
        print("--event and --page need --file: say which data file the event is in, for example "
              "--file Map014.json --event 3.", file=sys.stderr)
        return 2
    if args.page is not None and args.event is None:
        print("--page needs --event: say which event the page belongs to.", file=sys.stderr)
        return 2
    if args.commands and not args.file:
        print("--commands lists every command of the chosen pages, which is long for a whole project: add --file "
              "(and --event, or --page, to narrow it).", file=sys.stderr)
        return 2
    try:
        files, problems = load_files(data_folder(Path(args.project)))
        walk = walk_files(files)
        tree = explore.select(explore.build_tree(files, walk), args.file, args.event, args.page)
    except (ProjectError, ValueError) as e:
        print(str(e), file=sys.stderr)
        return 2
    if not tree:
        print("There are no events with commands here yet. Add an event with at least one command in RPG Maker MZ, "
              "save the project, and run explore again.")
    for line in explore.render_tree(files, walk, tree, expand=args.commands):
        print(line)
    problems = [f"{p}." for p in walk.problems] + [f"{p.file} {p.message}." for p in problems]
    for problem in problems[:10]:
        print(f"Problem: {problem}", file=sys.stderr)
    return 1 if problems else 0


def _lint(args) -> int:
    try:
        folder = data_folder(Path(args.project))
        files, problems = load_files(folder)
        walk = walk_files(files)
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    if args.file is not None and args.file not in files:
        unreadable = [q for q in problems if q.file == args.file]
        if unreadable:                           # the file is there, but could not be read
            print(f"{args.file} could not be read: {unreadable[0].message}. Fix the file (or restore it from a "
                  "backup) and run lint again.", file=sys.stderr)
            return 2
        print(f"{args.file} is not a data file of this project. Check the name (it is case sensitive and ends in "
              f".json, for example Map014.json), or leave --file out to look at every file.", file=sys.stderr)
        return 2
    report = lint.lint(files, walk, args.file, read_plugin_list(folder))
    if args.file is not None:
        report = lint.LintReport(tuple(f for f in report.findings if f.file == args.file), report.pages,
                                 report.not_checked)
    for line in lint.render(report):
        print(line)
    problems = [f"{p}." for p in walk.problems] + [f"{p.file} {p.message}." for p in problems]
    for problem in problems[:10]:
        print(f"Problem: {problem}", file=sys.stderr)
    return 1 if problems else 0


def _plugins(args) -> int:
    try:
        folder = data_folder(Path(args.project))
        files, problems = load_files(folder)
        walk = walk_files(files)
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    report = plugins.plugin_commands(walk)
    if args.template is not None:
        if args.plugin is not None:
            print("--template writes the starting file for the whole project: leave --plugin out.", file=sys.stderr)
            return 2
        return _plugin_template(args, folder, report)
    try:
        found = None if args.no_plugin_effects else read_plugin_effects(folder.parent, args.plugin_effects)
    except EffectsError as e:
        print(str(e), file=sys.stderr)
        return 2
    effects = None
    if found is not None:
        effects, effects_path = found
        print(f"Plugin effects: read from {effects_path} ({effects.count()} commands declared).")
    if args.plugin is not None and not any(args.plugin in (k.name, k.plugin) for k in report.kinds):
        print(f"No command of a plugin called {args.plugin} is used in this project. Check the name (it is case "
              "sensitive): run plugins without --plugin to see the names.", file=sys.stderr)
        return 2
    for line in plugins.render(report, args.plugin, read_plugin_list(folder), effects):
        print(line)
    problems = [f"{p}." for p in walk.problems] + [f"{p.file} {p.message}." for p in problems]
    for problem in problems[:10]:
        print(f"Problem: {problem}", file=sys.stderr)
    return 1 if problems else 0


def _plugin_template(args, folder: Path, report) -> int:
    path = Path(args.template)
    project = folder.parent.resolve()
    if path.resolve() == project or project in path.resolve().parents:
        print("The starting file must not be written inside the project folder: nothing but apply writes there. "
              "Choose a folder outside it, then copy the file in as rpgsa-plugin-effects.json if you want it found "
              "by itself.", file=sys.stderr)
        return 2
    if path.exists():
        print(f"{path} is already there, and the tool never overwrites a file. Choose another name.", file=sys.stderr)
        return 2
    if not path.parent.is_dir():
        print(f"The folder {path.parent} does not exist. Make it first, or choose another place.", file=sys.stderr)
        return 2
    data = plugins.template(report)
    text = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
    try:
        with open(path, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
    except OSError as e:
        print(f"Could not write {path}: {e.strerror or e}. Choose another place.", file=sys.stderr)
        return 2
    kinds = sum(len(entry["commands"]) for entry in data["plugins"].values())
    print(f"Wrote {path}: {kinds} plugin commands of {len(data['plugins'])} plugins, none declared yet. For each "
          'command you have checked, add "touches": [...] with the words it can touch (' + ", ".join(WORDS) +
          '); [] says it touches none of them. Then use it with --plugin-effects, or copy it into the project '
          "folder as rpgsa-plugin-effects.json so that it is found by itself.")
    return 0


def _print(args) -> int:
    if (args.event is not None or args.page is not None) and not args.file:
        print("--event and --page need --file: say which data file the event is in, for example "
              "--file Map014.json --event 3.", file=sys.stderr)
        return 2
    if args.page is not None and args.event is None:
        print("--page needs --event: say which event the page belongs to.", file=sys.stderr)
        return 2
    if args.out is not None and (args.event is not None or args.page is not None):
        print("A single event or page is for reading on the console, so it cannot be combined with --out "
              "(a file of text must hold the whole data file).", file=sys.stderr)
        return 2
    try:
        if args.out is None:
            if not args.file:
                print("Printing a whole project needs a folder to put the files in: add --out FOLDER "
                      "(outside the game's data folder), or choose one file with --file.", file=sys.stderr)
                return 2
            text, problems = print_one(Path(args.project), args.file, args.event, args.page)
            sys.stdout.write(text)
            for problem in problems[:10]:
                print(f"Problem: {problem}", file=sys.stderr)
            return 1 if problems else 0
        report = print_project(Path(args.project), Path(args.out), args.file)
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    print(f"Wrote {len(report.written)} text files to {args.out} ({report.lines} lines). The project was not changed.")
    if report.raw_lines or report.raw_lists:
        print(f"  Not in words yet: {report.raw_lines} commands and {report.raw_lists} whole lists are written as "
              "`raw` lines (exact, just not readable).")
    for problem in report.problems[:10]:
        print(f"  Problem: {problem}")
    if len(report.problems) > 10:
        print(f"  ... and {len(report.problems) - 10} more problems")
    return 1 if report.problems else 0


def _check_text(args) -> int:
    try:
        report = check_text(args.path)
    except TextCheckError as e:
        print(str(e), file=sys.stderr)
        return 2
    for result in report.results:
        if result.error:
            print(result.error)
        else:
            note = "" if result.has_base else "; it has no `#! base` line, so it cannot be applied to a project"
            print(f"{result.path}: fine ({result.lists} command lists, {result.commands} commands{note})")
    bad = len(report.refused)
    if bad:
        print(f"{bad} of {len(report.results)} files cannot be read back yet. Each is reported at its first mistake: "
              "fix it and run the command again. Nothing was changed.")
        return 1
    print(f"All {len(report.results)} files can be read back. Nothing was changed.")
    return 0


def _plan_text(args) -> int:
    try:
        plan = make_text_plan(Path(args.project), args.path)
    except (ProjectError, TextCheckError) as e:
        print(str(e), file=sys.stderr)
        return 2
    for line in render_text_plan(plan):
        print(line)
    return 0 if plan.ok else 1


def _check(args) -> int:
    print("Checking every command list; this can take a few minutes for a big project...", flush=True)
    try:
        report = check_project(Path(args.project))
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    print(f"Checked {report.files} files: {report.command_lists} command lists ({report.commands} commands) "
          f"and {report.route_lists} movement routes. Nothing was changed.")
    for gate, meaning in GATES.items():
        count = report.failed(gate)
        print(f"  {gate}: {'pass' if not count else f'{count} FAILED'}  ({meaning})")
    for failure in report.failures[:10]:
        print(f"    {failure.gate} · {failure.where}: {failure.detail}")
    if len(report.failures) > 10:
        print(f"    ... and {len(report.failures) - 10} more")
    for problem in report.problems[:10]:
        print(f"  Problem: {problem}")
    if len(report.problems) > 10:
        print(f"  ... and {len(report.problems) - 10} more problems")
    if report.raw_lists or report.raw_commands:
        bits = []
        if report.raw_lists:
            bits.append(f"{len(report.raw_lists)} lists that the block rules do not describe (kept exactly as they are)")
        if report.raw_commands:
            bits.append(f"{sum(report.raw_commands.values())} commands the tool does not know "
                        f"(codes {', '.join(str(c) for c in report.raw_commands)})")
        print("  Not understood, but kept exactly: " + "; ".join(bits) + ".")
    if report.seen:
        print("  Block shapes in this project: " + ", ".join(f"{n} x {c}" for n, c in sorted(report.seen.items())) + ".")
    if report.not_seen:
        print("  Not in this project, so not exercised: " + ", ".join(report.not_seen) + ".")
    if report.ok:
        print("All gates pass.")
        return 0
    print("Some gates failed. Do not edit this project's event lists with this version; "
          "send the lines above so it can be fixed.")
    return 1


def _quote(text: str, windows: bool | None = None) -> str:
    """One shell argument, so that a path with spaces can be pasted back into a terminal."""
    if windows is None:
        windows = os.name == "nt"
    return subprocess.list2cmdline([text]) if windows else shlex.quote(text)


def _apply(args) -> int:
    pairs, error = _pairs(args)
    if error:
        print(error, file=sys.stderr)
        return 2
    try:
        snapshot = read_snapshot(Path(args.project))
        plan = make_plan(snapshot.walk, pairs, snapshot.limits, snapshot.signatures)
        for line in render_plan(plan):
            print(line)
        if not plan.ok:
            return 1
        print()
        result = apply_plan(Path(args.project), plan, confirm=args.confirm)
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    except ApplyError as e:
        print(file=sys.stderr)
        print(str(e), file=sys.stderr)
        if plan.needs_confirmation and not args.confirm:
            print("Run the same command again with --confirm to go ahead.", file=sys.stderr)
        return 1
    files = f"{len(result['files'])} {'file' if len(result['files']) == 1 else 'files'} ({', '.join(result['files'])})"
    if result["numbers"]:
        print(f"Done: {result['numbers']} numbers changed in {files}.")
    else:
        print(f"Done: changed {files}.")
    if result["splits"]:
        print(f"{result['splits']} {'range' if result['splits'] == 1 else 'ranges'} of IDs split into several commands.")
    print("Checked after writing: the files the plan did not name are unchanged, every old number lost its uses "
          "and every new number holds exactly the uses that moved to it.")
    print(f"Backup of the originals: {result['folder']}")
    print(f"To put everything back: python -m rpg_story_adjuster undo {_quote(args.project)}")
    return 0


def _apply_text(args) -> int:
    try:
        plan = make_text_plan(Path(args.project), args.path)
    except (ProjectError, TextCheckError) as e:
        print(str(e), file=sys.stderr)
        return 2
    for line in render_text_plan(plan, applying=True):
        print(line)
    if not plan.ok:
        return 1
    print()
    try:
        result = apply_text_plan(Path(args.project), plan)
    except NothingToApply as e:
        print(str(e))
        return 0
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    except ApplyError as e:
        print(file=sys.stderr)
        print(str(e), file=sys.stderr)
        return 1
    files = result["files"]
    print(f"Done: {result['lists']} command {'list' if result['lists'] == 1 else 'lists'} changed in {len(files)} "
          f"{'file' if len(files) == 1 else 'files'} ({', '.join(files)}).")
    print("Checked after writing: no other file changed, every changed list says what your text said, and the "
          "changed files print and read back.")
    print(f"Backup of the originals: {result['folder']}")
    print(f"To put everything back: python -m rpg_story_adjuster undo {_quote(args.project)}")
    print("Your text files are now out of date (the project changed). Print again before the next edit.")
    return 0


def _undo(args) -> int:
    try:
        done = undo_operation(Path(args.project), args.operation)
    except ProjectError as e:
        print(str(e), file=sys.stderr)
        return 2
    except ApplyError as e:
        print(str(e), file=sys.stderr)
        return 1
    files = done["restored"]
    print(f"Undone: operation {done['operation']}. "
          f"{len(files)} {'file' if len(files) == 1 else 'files'} put back"
          f"{' (' + ', '.join(files) + ')' if files else ''}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
