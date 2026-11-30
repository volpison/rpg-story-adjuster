"""The command line. Thin: reads arguments, calls the library, prints. Nothing here changes a project."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rpg_story_adjuster import __version__
from rpg_story_adjuster.project import ProjectError, walk_project
from rpg_story_adjuster.report import render
from rpg_story_adjuster.scan import SWITCH, VARIABLE, scan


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
    return parser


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


if __name__ == "__main__":
    sys.exit(main())
