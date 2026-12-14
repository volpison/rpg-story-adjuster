"""Where does the time go when a number is changed? Read-only: nothing is written to the project.

    python scripts/time_phases.py PROJECT --switch 45 --to 900
    python scripts/time_phases.py PROJECT --variable 280 --to 900

It repeats, in memory, the steps of preview, apply and reload, and prints the seconds of each. Send the output
when asking why something is slow."""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rpg_story_adjuster.speed import without_gc                 # noqa: E402  (apply runs this step with it)
from rpg_story_adjuster.apply import _patched_files            # noqa: E402  (the same step apply runs)
from rpg_story_adjuster.plan import make_plan                   # noqa: E402
from rpg_story_adjuster.project import data_folder, read_snapshot  # noqa: E402
from rpg_story_adjuster.scan import scan                        # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("project")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--switch", type=int)
    group.add_argument("--variable", type=int)
    ap.add_argument("--to", type=int, required=True, help="a new number nobody uses")
    args = ap.parse_args()
    kind, old = ("switch", args.switch) if args.switch else ("variable", args.variable)

    folder = data_folder(Path(args.project))
    files = sorted(folder.glob("*.json"))
    print(f"{len(files)} json files, {sum(f.stat().st_size for f in files) / 1e6:.1f} MB in {folder.name}")
    rows = []

    def step(name, fn):
        started = time.monotonic()
        result = fn()
        rows.append((name, time.monotonic() - started))
        print(f"  {rows[-1][1]:7.2f} s  {name}", flush=True)
        return result

    snapshot = step("read the project (the first time: preview)", lambda: read_snapshot(folder, keep=True))
    step("read it again, reusing the parts (apply's check after writing)",
         lambda: read_snapshot(folder, snapshot.parts))
    plan = step("make the plan (preview)",
                lambda: make_plan(snapshot.walk, [(kind, old, args.to)], snapshot.limits, snapshot.signatures))
    print(f"      the plan: ok={plan.ok}, {len(plan.changes)} numbers in {len(plan.files)} files")
    if not plan.ok:
        from rpg_story_adjuster import report
        print("      the plan cannot be applied, so the patch step below has nothing to do. Why:")
        for line in report.render_plan(plan)[:12]:
            print("      " + line)
        print("      Run again with --to a number that no switch or variable uses, within the game's limit.")
    originals = {name: (folder / name).read_bytes() for name in snapshot.signatures}
    step("patch the changed files in memory (apply, before writing)", lambda: without_gc(_patched_files)(originals, plan))
    step("scan for the old and the new number (apply's check, twice)",
         lambda: [scan(snapshot.walk, kind, n) for n in (old, args.to)])
    from rpg_story_window import viewmodel
    first = step("reload for the window: read, walk, build the tree", lambda: viewmodel.load(folder))
    step("the same again, reusing the earlier read (what the window does now)", lambda: viewmodel.load(folder, first))
    print(f"  {sum(t for _, t in rows):7.2f} s  all of it (apply itself also writes a backup and the files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
