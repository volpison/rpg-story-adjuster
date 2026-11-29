"""A small map file in the layout RPG Maker MZ writes: `{`, a newline, the fields on one line, then each event
and each top-level list on its own line. Built from the layout of real MZ maps; contains no real game text."""

MAP_LAYOUT = (
    b'{\n'
    b'"autoplayBgm":true,"displayName":"","height":2,"note":"","width":3,\n'
    b'"data":[2048,2048,2048,2048,2048,2048],\n'
    b'"events":[\n'
    b'null,\n'
    b'{"id":1,"name":"EV001","note":"","pages":[{"conditions":{"switch1Id":28,"switch1Valid":true},'
    b'"list":[{"code":111,"indent":0,"parameters":[1,4,0,10,1]},'
    b'{"code":122,"indent":1,"parameters":[4,4,0,3,0,17,0]},'
    b'{"code":401,"indent":1,"parameters":["Line \\"one\\" \xc3\xa9"]},'
    b'{"code":121,"indent":1,"parameters":[24,24,0]},'
    b'{"code":0,"indent":0,"parameters":[]}]}],"x":4,"y":7}\n'
    b']}'
)

# Paths into MAP_LAYOUT
LIST = ("events", 1, "pages", 0, "list")
BRANCH_VAR = LIST + (0, "parameters", 1)         # 4
SET_TARGET = LIST + (1, "parameters", 0)         # 4
SWITCH_RANGE = LIST + (3, "parameters", 0)       # 24


# --- a small project: shapes of MZ's own files (the map from the layout above; the common event and the
# --- troop in the shape MZ's defaults have). No real game text.
import json  # noqa: E402


def command(code, params, indent=0):
    return {"code": code, "indent": indent, "parameters": params}


def route_step(code, params=None):
    """A movement route step as MZ saves it: no indent entry value, and no parameters entry when empty."""
    step = {"code": code, "indent": None}
    if params is not None:
        step["parameters"] = params
    return step


def project_data():
    """{file name: parsed JSON} for a tiny project: a map with two events, a common event and a troop."""
    route = {"list": [route_step(1), route_step(29, [3]), {"code": 0}], "repeat": False, "skippable": False,
             "wait": True}
    page_a = {"conditions": {"switch1Id": 28, "switch1Valid": True},
              "moveRoute": {"list": [{"code": 0, "parameters": []}], "repeat": True, "skippable": False, "wait": False},
              "list": [command(111, [1, 4, 0, 10, 1]), command(122, [4, 4, 0, 3, 0, 17, 0], 1),
                       command(205, [-1, route], 1), command(505, [route_step(1)], 1),
                       command(505, [route_step(29, [3])], 1), command(0, [], 1),
                       command(412, []), command(0, [])]}
    page_b = {"conditions": {}, "moveRoute": {"list": [{"code": 0, "parameters": []}]},
              "list": [command(121, [24, 24, 0]), command(0, [])]}
    game_map = {"displayName": "", "width": 3, "height": 2, "data": [0] * 6,
                "events": [None,
                           {"id": 1, "name": "Innkeeper", "x": 4, "y": 7, "pages": [page_a, page_b]},
                           {"id": 3, "name": "", "x": 0, "y": 0, "pages": [dict(page_b)]}]}
    common = [None, {"id": 1, "name": "Heal", "switchId": 1, "trigger": 0,
                     "list": [command(125, [0, 0, 100]), command(0, [])]}]
    troops = [None, {"id": 1, "name": "Slimes", "members": [],
                     "pages": [{"conditions": {}, "span": 0, "list": [command(121, [5, 5, 1]), command(0, [])]}]}]
    return {"Map001.json": game_map, "CommonEvents.json": common, "Troops.json": troops}


def write_project(folder, data=None):
    """Write project_data() as a data folder (UTF-8, as MZ writes it) and return the folder."""
    from pathlib import Path
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "System.json").write_bytes(b'{"gameTitle":"Test"}')
    for name, value in (data or project_data()).items():
        (folder / name).write_bytes(json.dumps(value, separators=(",", ":"), ensure_ascii=False).encode("utf-8"))
    return folder
