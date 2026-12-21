"""Steps about what the project holds: map names, a project without events, and that no file of the game was changed.

Each function is one step of `python -m rpg_story_window.smoke_test_qt`, in the order that file runs them; `ctx` holds
what the steps share (see `harness.Context`)."""
from __future__ import annotations

from pathlib import Path

from rpg_story_window.smoke_steps.harness import pump, step


def map_names(ctx):
    project_data = ctx.project_data
    tmp = ctx.tmp
    viewmodel = ctx.viewmodel
    win = ctx.win
    write_project = ctx.write_project
    with step("map names from MapInfos.json: on the rows of the tree, found by the search, in the file picker") as s:
        import json as _json
        named = Path(tmp.name) / "named"
        named_data = project_data()
        named_data["Map002.json"] = named_data["Map001.json"]            # a second map file
        named_data["Map003.json"] = {"events": [None], "data": [0]}          # a map with no events: only a folder
        named_folder = write_project(named, named_data)
        (named_folder / "MapInfos.json").write_text(_json.dumps([
            None, {"id": 1, "name": "Campus", "parentId": 0, "order": 1, "expanded": True},
            {"id": 2, "name": "Campus_Night", "parentId": 1, "order": 2, "scrollX": 5, "scrollY": 6},
            {"id": 3, "name": "Lobby", "parentId": 0, "order": 3},
            {"id": 4, "name": "Annex", "parentId": 3, "order": 4}]),                # listed, its file is not there
            encoding="utf-8")
        before_bytes = (named_folder / "Map001.json").read_bytes()
        assert win.open_project(str(named_folder)) is True
        pump()
        rows = {win.tree.topLevelItem(i).text(0): win.tree.topLevelItem(i) for i in range(win.tree.topLevelItemCount())}
        assert "Map001.json  —  Campus" in rows and "Map002.json  —  Campus › Campus_Night" in rows, list(rows)
        win.search.setText("campus_night")                              # the name of a map finds its row
        win.run_search()
        pump()
        shown = [t for t, item in rows.items() if not item.isHidden()]
        assert shown == ["Map002.json  —  Campus › Campus_Night"], shown
        win.search.setText("campus")                                    # the name of a folder finds all below it
        win.run_search()
        pump()
        assert not any(rows[t].isHidden() for t in rows if "Campus" in t), "a map under Campus is hidden"
        assert rows["Map003.json  —  Lobby"].isHidden(), "the search kept a map that does not match"
        win.search.setText("")
        pump()
        folder_row = rows["Map003.json  —  Lobby"]                      # a map that is only a folder has a row too
        assert folder_row.text(1) == "no events, a folder for 1 map", folder_row.text(1)
        assert rows["Map004.json  —  Lobby › Annex"].text(1) == "not in the data folder"
        win.tree.setCurrentItem(folder_row)
        pump()
        shown = win.properties.toPlainText()
        assert "map name: Lobby" in shown and "only serves as a folder for other maps" in shown, shown
        assert not win.edit_text_button.isEnabled(), "a map without events offers text to edit"
        assert folder_row.childCount() == 0
        win.tree.setCurrentItem(rows["Map002.json  —  Campus › Campus_Night"])
        pump()
        shown = win.properties.toPlainText()
        assert "map name: Campus_Night" in shown and "parent map: Map001.json (Campus)" in shown, shown
        win.tree.setCurrentItem(rows["Map001.json  —  Campus"])
        pump()
        shown = win.properties.toPlainText()
        assert "parent map: none" in shown and "maps inside it: 1: Map002.json (Campus_Night)" in shown, shown
        picks = dict(viewmodel.files_with_text(win.loaded))
        assert picks["Map002.json"].startswith("Campus › Campus_Night — "), picks["Map002.json"]
        assert "Map003.json" not in picks and "Map004.json" not in picks, "the picker offers a map without events"
        assert (named_folder / "Map001.json").read_bytes() == before_bytes, "reading MapInfos.json changed a file"
        s.note = "2 map rows with names and places, the search finds by name, the picker says it too, the Properties box names the parent map, a folder map and a missing map have rows"


def no_events_help(ctx):
    tmp = ctx.tmp
    win = ctx.win
    with step("a project without events shows the help text") as s:
        empty = Path(tmp.name) / "empty"
        empty.mkdir()
        (empty / "System.json").write_text("{}", encoding="utf-8")
        assert win.open_project(str(empty)) is True
        pump()
        assert win.tree.topLevelItemCount() == 0
        assert "no events" in win.help.text()


def nothing_changed(ctx):
    snapshot = ctx.snapshot
    untouched = ctx.untouched
    with step("no file of the project was changed") as s:
        assert snapshot() == untouched, "a file of the project changed"
        s.note = "every file has the same bytes as before"
