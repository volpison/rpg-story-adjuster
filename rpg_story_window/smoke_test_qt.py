"""Drives the REAL window (real PySide6, hidden) through its main flows. Run it by hand; CI does not have PySide6.

    python -m rpg_story_window.smoke_test_qt                 # builds a small test project in a temp folder
    python -m rpg_story_window.smoke_test_qt --show          # the same, with a visible window
    python -m rpg_story_window.smoke_test_qt --project "D:\\Games\\MyGame\\data"
                                                             # READ-ONLY timings on your own project: open it,
                                                             # open every page, select every command of the
                                                             # first pages. Nothing is written to it.

Prints PASS/FAIL per step with timings. Exit code 0 = everything passed."""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rpg_story_window.smoke_steps import changing, editors, harness, opening, project  # noqa: E402
from rpg_story_window.smoke_steps.harness import RESULTS, Context, pump, step  # noqa: E402


def main() -> int:
    import faulthandler
    faulthandler.enable()
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", help="read-only timing run on this existing project")
    ap.add_argument("--show", action="store_true", help="visible window (default: hidden)")
    args = ap.parse_args()
    if not args.show:
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    with step("import PySide6 and the window") as s:
        import PySide6
        from PySide6.QtWidgets import QApplication, QMessageBox
        from rpg_story_window import viewmodel
        from rpg_story_window.window import MainWindow
        s.note = f"PySide6 {getattr(PySide6, '__version__', '?')}"
    if not RESULTS[-1][1]:
        return 1

    harness.APP = QApplication.instance() or QApplication(sys.argv)
    popups: list = []
    QMessageBox.warning = staticmethod(lambda *a, **k: popups.append([str(x) for x in a[1:3]]))   # would block

    settings_home = tempfile.TemporaryDirectory(prefix="rpgsa_settings_")      # the test never touches your own settings
    os.environ["RPGSA_CONFIG"] = settings_home.name

    win = None                                 # stays None if the window cannot be made: every step then fails by itself
    with step("create the window") as s:
        win = MainWindow()
        if args.show:
            win.show()
        pump()
        assert win.tree.topLevelItemCount() == 0
        assert win.help.isVisibleTo(win) or not win.isVisible()

    tmp = tempfile.TemporaryDirectory(prefix="rpgsa_smoke_")
    try:
        if args.project:
            folder = args.project
        else:
            from tests.fixtures import project_data, write_project
            folder = str(write_project(Path(tmp.name) / "data", project_data()))

        def snapshot_of(where):
            import hashlib
            base = Path(where)
            from rpg_story_adjuster.apply import backups_folder
            backups = backups_folder(base)                  # the tool's own backups are allowed to appear
            return {str(f.relative_to(base)): hashlib.sha256(f.read_bytes()).hexdigest()    # no asset kept in memory
                    for f in base.rglob("*") if f.is_file() and backups not in f.parents}

        def snapshot():
            return snapshot_of(folder)

        ctx = Context(win=win, args=args, popups=popups, tmp=tmp, folder=folder, viewmodel=viewmodel,
                      project_data=None if args.project else project_data,
                      write_project=None if args.project else write_project,
                      snapshot_of=snapshot_of, snapshot=snapshot, untouched=None)
        own = not args.project                  # steps that need the test project (they write to it, then Undo)

        opening.no_project_gives_message(ctx)
        ctx.untouched = snapshot()               # after the probe, as before: a file that cannot be read must not hide it
        opening.open_project(ctx)
        opening.open_every_page(ctx)
        opening.select_file(ctx)
        opening.select_command(ctx)
        opening.records_and_text_panes(ctx)
        opening.find_uses_and_jump(ctx)
        opening.picker_and_search(ctx)
        changing.preview_dialog(ctx)
        changing.progress_runner(ctx)
        if own:
            changing.change_number_and_undo(ctx)
            changing.edit_page_text(ctx)
        editors.editor_colours_and_keys(ctx)
        editors.text_look(ctx)
        changing.backups_list(ctx)
        editors.several_files(ctx)
        editors.find_box(ctx)
        if own:
            editors.own_editor(ctx)
            project.map_names(ctx)
            changing.find_and_replace_all(ctx)
            project.no_events_help(ctx)
        project.nothing_changed(ctx)
    finally:
        if win is not None:
            win.close()
        tmp.cleanup()
        settings_home.cleanup()

    failed = [r for r in RESULTS if not r[1]]
    print()
    print(f"{len(RESULTS) - len(failed)} passed, {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
