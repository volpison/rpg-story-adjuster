"""The command line. Thin: reads arguments, calls the library, prints. Nothing here changes a project."""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from rpg_story_adjuster import __version__
from rpg_story_adjuster.plan import make_plan
from rpg_story_adjuster.project import ProjectError, read_snapshot, walk_project
from rpg_story_adjuster.report import render, render_plan
from rpg_story_adjuster.scan import SWITCH, VARIABLE, scan

_PLAIN_NUMBER = re.compile(r"[0-9]+")            # ASCII digits only: str.isdigit() accepts "\u00b2"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rpg_story_adjuster",
        description="Tools for the event logic of RPG Maker MZ projects. Nothing here changes your project.")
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


if __name__ == "__main__":
    sys.exit(main())
