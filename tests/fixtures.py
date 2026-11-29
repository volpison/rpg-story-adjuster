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
