"""One command list that has every kind of command the printer has words for, built from the tables of
tests/test_forms.py and tests/test_routes.py. Its printed text is tests/golden/families.rpgsa: a readable
sample of the whole syntax, and what the tests of the editor support (colours) can be tried on."""
from tests import test_forms as f
from tests.test_routes import move, route_records


def commands() -> list:
    out: list = []

    def add(code, params, indent=0, **extra):
        d = {"code": code, "indent": indent, "parameters": params}
        d.update(extra)
        out.append(d)

    def end(indent):
        add(0, [], indent)

    for params, _ in f.TextAndChoiceTests.TEXT:
        add(101, params)
        add(401, ["Line one. "])
        add(401, [r"\C[2]Line two\C[0] with a | pipe"])
    for params, _ in f.TextAndChoiceTests.CHOICES:
        add(102, params)
        for i, choice in enumerate(params[0]):
            add(402, [i, choice])
            add(121, [i + 1, i + 1, 0], 1)
            end(1)
        if params[1] == -2:
            add(403, [])
            end(1)
        add(404, [])
    for params, _ in f.BranchTests.CASES:
        add(111, params)
        add(121, [1, 1, 0], 1)
        end(1)
        if params[0] == 0:
            add(411, [])
            add(121, [1, 1, 1], 1)
            end(1)
        add(412, [])
    add(112, [])
    add(118, ["Again"], 1)
    add(113, [], 1)
    add(119, ["Again"], 1)
    end(1)
    add(413, [])
    add(301, [0, 21, True, True])
    add(601, [])
    add(121, [2, 2, 0], 1)
    end(1)
    add(602, [])
    end(1)
    add(603, [])
    end(1)
    add(604, [])
    for code, params, _ in (f.SmallFamiliesTests.CASES + f.MediaTests.CASES + f.ScreenTests.CASES + f.ChangeTests.CASES):
        if code in (112, 301):
            continue
        add(code, params)
        if code == 105:
            add(405, ["Long ago..."])
        if code == 357:
            add(657, ["Label = Set Choice State"])
    add(302, [0, 41, 0, 0, False])
    add(605, [1, 3, 1, 500])
    add(605, [2, 4, 1, 0])
    add(302, [0, 7, 1, 40, True])
    add(108, ["A note"])
    add(408, ["and a second line "])
    add(355, ["var x = 1;"])
    add(655, ["if (x) { y(); }"])
    out.extend(route_records([move(16), move(15, 30), move(27, 5), move(1), move(14, 1, -2), move(45, "this.x += 1;")]))
    out.extend(route_records([move(2)], character=0, repeat=True, wait=False))
    out.extend(route_records([{"code": 17}, {"code": 15, "parameters": [3]}, {"code": 2, "indent": 0}]))
    add(9001, [1, "unknown"], collapsed=True)
    for params, _ in f.VariableTests.CASES:
        add(122, params)
    add(121, [321, 321, 1])
    add(121, [10, 12, 0])
    end(0)
    return out
