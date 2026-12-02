"""The command table: for each event command code, which parameter slots hold a switch or variable ID.

This is the single source of truth for "where can an ID hide". Scanning, printing and parsing all ask
this module; nothing else may hard-code a parameter position.

Every entry here is written from MZ's own definition of the command (the typed definitions in
`rmmz-types` `commands.d.ts` and the behaviour of `Game_Interpreter` in `rmmz_objects.js`), and
`tests/test_command_table.py` lists the shapes MZ defines for each code. See docs/technical/testing.md.
A table that agrees with its own tests but not with MZ is the worst bug this project can have.

What `roles(params)` returns
  Only the slots that matter, as `Role` objects. A slot that is not listed holds something else (a
  constant, a flag, an item ID ...) and is never scanned or rewritten. A command whose shape is
  incomplete or odd (too few parameters, a flag that is not an int) yields nothing for the part it
  cannot place, never an exception and never a guess.

What is not covered yet is listed in `KNOWN_GAPS`, with the reason, so that the gap is visible and
tested instead of silent.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Sequence

KINDS = ("switch", "variable", "switch_range", "variable_range", "script", "text")
USES = ("set", "read", "condition", "script", "text")


@dataclass(frozen=True)
class Role:
    """One meaningful slot of a command's `parameters` list.

    kind        what the slot holds: a switch ID, a variable ID, a range of either (the slot at `index` is
                the first ID and the slot at `end_index` the last), a script string, or text that may
                contain control codes such as \\V[n].
    index       the position in `parameters`.
    end_index   only for ranges: the position of the last ID.
    use         what the command does with it: "set" (writes the switch or variable), "read" (reads it as a
                value or an address), "condition" (tests it in a Conditional Branch); a script or a text
                slot has the use "script" or "text".
    """
    kind: str
    index: int
    end_index: int | None = None
    use: str = "read"

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown role kind {self.kind!r}")
        if (self.end_index is not None) != self.kind.endswith("_range"):
            raise ValueError("end_index is for ranges, and only for ranges")
        if self.kind in ("script", "text"):
            object.__setattr__(self, "use", self.kind)
        elif self.use not in ("set", "read", "condition"):
            raise ValueError(f"unknown use {self.use!r} for a switch or variable")


@dataclass(frozen=True)
class CommandSpec:
    code: int
    name: str
    roles_fn: Callable[[Sequence], tuple]

    def roles(self, params: Sequence) -> tuple:
        if not isinstance(params, (list, tuple)):
            return ()
        return tuple(r for r in self.roles_fn(params) if _fits(r, params))


def _fits(role: Role, params: Sequence) -> bool:
    last = role.end_index if role.end_index is not None else role.index
    return role.index < len(params) and last < len(params)


def _is(params: Sequence, i: int, value: int) -> bool:
    """params[i] is exactly the int `value` (JSON true is not 1 here)."""
    return i < len(params) and type(params[i]) is int and params[i] == value


# --------------------------------------------------------------------------------------------
# Roles of the parts that are shared by several commands
# --------------------------------------------------------------------------------------------

def _operand_variable(params: Sequence, type_slot: int, value_slot: int, use: str = "read") -> tuple:
    """An operand that is "constant" (type 0) or "variable" (type 1): the value slot is a variable ID."""
    return (Role("variable", value_slot, use=use),) if _is(params, type_slot, 1) else ()


def _actor_variable(params: Sequence) -> tuple:
    """Actor commands: [0] is 0 for a fixed actor ID and 1 for an actor ID read from the variable at [1]."""
    return (Role("variable", 1),) if _is(params, 0, 1) else ()


# --------------------------------------------------------------------------------------------
# One function per command whose roles depend on its parameters
# --------------------------------------------------------------------------------------------

def _r121(p):  # Control Switches: [start, end, 0 ON | 1 OFF]
    return (Role("switch_range", 0, 1, use="set"),)


def _r122(p):  # Control Variables: [start, end, operation, operandType, operand ...]
    roles = [Role("variable_range", 0, 1, use="set")]
    if _is(p, 3, 1):              # operand type 1: the operand at [4] is a variable ID
        roles.append(Role("variable", 4))
    elif _is(p, 3, 4):            # operand type 4: the operand at [4] is a script
        roles.append(Role("script", 4))
    # types 0 (constant), 2 (random min, max) and 3 (game data: item, actor, ... IDs) hold no switch or variable
    return tuple(roles)


def _r111(p):  # Conditional Branch: [type, ...]
    if _is(p, 0, 0):              # [0, switchId, 0 ON | 1 OFF]
        return (Role("switch", 1, use="condition"),)
    if _is(p, 0, 1):              # [1, variableId, operandType, operand, comparison]
        return (Role("variable", 1, use="condition"),) + _operand_variable(p, 2, 3, use="condition")
    if _is(p, 0, 12):             # [12, script]
        return (Role("script", 1),)
    # self switch, timer, actor, enemy, character, gold, item, weapon, armor, button, vehicle: no switch or variable
    return ()


def _r125(p):  # Change Gold: [operation, operandType, operand]
    return _operand_variable(p, 1, 2)


def _r126_128(p):  # Change Items / Weapons / Armors: [id, operation, operandType, operand (, includeEquip)]
    return _operand_variable(p, 2, 3)


def _r201(p):  # Transfer Player: [designation, map, x, y, direction, fade]; designation 1: map, x, y are variables
    return tuple(Role("variable", i) for i in (1, 2, 3)) if _is(p, 0, 1) else ()


def _r202(p):  # Set Vehicle Location: [vehicle, designation, map, x, y]; designation 1: variables
    return tuple(Role("variable", i) for i in (2, 3, 4)) if _is(p, 1, 1) else ()


def _r203(p):  # Set Event Location: [event, designation, x, y, direction]; designation 1: x, y are variables
    return tuple(Role("variable", i) for i in (2, 3)) if _is(p, 1, 1) else ()


def _r231_232(p):  # Show / Move Picture: [..., designation at 3, x at 4, y at 5, ...]; designation 1: variables
    return tuple(Role("variable", i) for i in (4, 5)) if _is(p, 3, 1) else ()


def _r285(p):  # Get Location Info: [variable (the result), type, designation, x, y]; designation 1: x, y variables
    roles = [Role("variable", 0, use="set")]            # the variable that receives the result
    if _is(p, 2, 1):
        roles += [Role("variable", 3), Role("variable", 4)]
    return tuple(roles)


def _r_actor_value(p):  # Change HP, MP, TP, EXP, Level: [actorMode, actor, operation, operandType, operand ...]
    return _actor_variable(p) + _operand_variable(p, 3, 4)


def _r_actor_only(p):  # Change State, Recover All, Change Skill: [actorMode, actor, ...]
    return _actor_variable(p)


def _r317(p):  # Change Parameter: [actorMode, actor, parameter, operation, operandType, operand]
    return _actor_variable(p) + _operand_variable(p, 4, 5)


def _r_enemy_value(p):  # Change Enemy HP, MP, TP: [enemy, operation, operandType, operand ...]
    return _operand_variable(p, 2, 3)


def _r301(p):  # Battle Processing: [designation, troop, canEscape, canLose]; designation 1: troop is a variable
    return (Role("variable", 1),) if _is(p, 0, 1) else ()


def _fixed(*roles: Role) -> Callable[[Sequence], tuple]:
    return lambda p: roles


# --------------------------------------------------------------------------------------------
# The table
# --------------------------------------------------------------------------------------------

_REGISTRY: dict = {}


def _register(code: int, name: str, fn: Callable[[Sequence], tuple]) -> None:
    if code in _REGISTRY:
        raise ValueError(f"command {code} registered twice")
    _REGISTRY[code] = CommandSpec(code, name, fn)


_register(101, "Show Text", _fixed(Role("text", 4)))            # [face, faceIndex, background, position, speaker name]
_register(102, "Show Choices", _fixed(Role("text", 0)))         # [choices (a list of strings), ...]
_register(103, "Input Number", _fixed(Role("variable", 0, use="set")))     # [variable, digits]
_register(104, "Select Item", _fixed(Role("variable", 0, use="set")))      # [variable, item type]
_register(111, "Conditional Branch", _r111)
_register(121, "Control Switches", _r121)
_register(122, "Control Variables", _r122)
_register(125, "Change Gold", _r125)
_register(126, "Change Items", _r126_128)
_register(127, "Change Weapons", _r126_128)
_register(128, "Change Armors", _r126_128)
_register(201, "Transfer Player", _r201)
_register(202, "Set Vehicle Location", _r202)
_register(203, "Set Event Location", _r203)
_register(231, "Show Picture", _r231_232)
_register(232, "Move Picture", _r231_232)
_register(285, "Get Location Info", _r285)
_register(301, "Battle Processing", _r301)
_register(311, "Change HP", _r_actor_value)
_register(312, "Change MP", _r_actor_value)
_register(313, "Change State", _r_actor_only)
_register(314, "Recover All", _r_actor_only)
_register(315, "Change EXP", _r_actor_value)
_register(316, "Change Level", _r_actor_value)
_register(317, "Change Parameter", _r317)
_register(318, "Change Skill", _r_actor_only)
_register(326, "Change TP", _r_actor_value)
_register(331, "Change Enemy HP", _r_enemy_value)
_register(332, "Change Enemy MP", _r_enemy_value)
_register(342, "Change Enemy TP", _r_enemy_value)
_register(355, "Script", _fixed(Role("script", 0)))
_register(401, "Show Text (continued)", _fixed(Role("text", 0)))
_register(405, "Show Scrolling Text (continued)", _fixed(Role("text", 0)))
_register(655, "Script (continued)", _fixed(Role("script", 0)))


# Commands that can hold a switch or variable but are NOT handled yet. Each one is a known gap, not an
# oversight: the scanner must say so for these codes instead of reporting "no hits".
KNOWN_GAPS = {
    356: "Plugin Command (MV style): the arguments are one free text string",
    357: "Plugin Command: arguments are only known from the plugin's own declaration",
}


# Command codes that cannot hold a switch, a variable or a script. Derived from the engine, not from memory:
# of the 113 command handlers in `Game_Interpreter` (rmmz_objects.js), the ones that read or write a switch or
# variable (directly, or through operateValue, iterateActorEx, picturePoint and operateVariable) or evaluate a
# script are exactly those registered above plus the gaps; the other 79 are listed here. Added to them are the
# structure codes that have no handler of their own (the end of a list and the ends and continuations of
# blocks). A code that is in none of the table, KNOWN_GAPS and NO_ID is "unknown": a scan says it was not covered.
NO_ID = frozenset({
    0, 105, 108, 112, 113, 115, 117, 118, 119, 123, 124, 129, 132, 133, 134, 135, 136, 137, 138, 139, 140,
    204, 206, 211, 212, 213, 214, 216, 217, 221, 222, 223, 224, 225, 230, 233, 234, 235, 236, 241, 242, 243,
    244, 245, 246, 249, 250, 251, 261, 281, 282, 283, 284, 302, 303, 319, 320, 321, 322, 323, 324, 325, 333,
    334, 335, 336, 337, 339, 340, 351, 352, 353, 354, 402, 403, 411, 413, 601, 602, 603,
    404, 408, 412, 604, 605, 657,
    # Set Movement Route holds no ID itself: the walker reads its route (parameters[1].list) as a route list,
    # whose steps are in ROUTE_STEPS. 505 only repeats those steps for the editor; the engine ignores it.
    205, 505,
})

# Movement route steps (the engine's Game_Character.ROUTE_* codes 0 to 45). Only three can hold an ID or a
# script: Switch ON, Switch OFF (a switch ID) and Script. Every other step holds no ID.
ROUTE_STEPS = {
    27: ("Switch ON", Role("switch", 0, use="set")),
    28: ("Switch OFF", Role("switch", 0, use="set")),
    45: ("Script", Role("script", 0)),
}
ROUTE_STEP_CODES = frozenset(range(0, 46))


def route_step(code: int):
    """(name, role) of a movement route step that holds an ID or a script, else None."""
    return ROUTE_STEPS.get(code)


def coverage_of(code: int) -> str:
    """How a command code is treated: "table" (roles are read), "gap" (can hold an ID, not read yet),
    "no_id" (holds no switch, variable or script) or "unknown" (not known to the project: not covered)."""
    if code in _REGISTRY:
        return "table"
    if code in KNOWN_GAPS:
        return "gap"
    return "no_id" if code in NO_ID else "unknown"


def get(code: int) -> CommandSpec | None:
    """The spec of a command code, or None when the table does not know it (the command is then left alone)."""
    return _REGISTRY.get(code)


def roles_for(code: int, params: Sequence) -> tuple:
    """The roles of a command's parameters; an empty tuple for an unknown code or an unusable shape."""
    spec = _REGISTRY.get(code)
    return spec.roles(params) if spec else ()


def codes() -> list:
    return sorted(_REGISTRY)


# --------------------------------------------------------------------------------------------
# Block rules: which commands open a block, and what the block looks like
# --------------------------------------------------------------------------------------------
# Like the ID roles, the shape of a block can depend on the parameters, so the rule is a function of them
# (Battle Processing has branches only when "Can Escape" or "Can Lose" is set). A rule says what the
# records of one block are, in order; `blocks.py` reads it and checks the file against it, and a list
# that does not follow the rules is kept as raw nodes instead of being guessed at.

# A command followed by lines that continue it, each with the same indent: Show Text and its lines, a
# comment and its lines, a script and its lines, a movement route and its (display-only) steps, a shop and
# its goods. Parameters of every line are kept as they are.
CONTINUATIONS = {101: 401, 105: 405, 108: 408, 205: 505, 302: 605, 355: 655, 357: 657}


@dataclass(frozen=True)
class Section:
    """A part of a block that opens with its own record (Else, When [choice], If Win ...)."""
    code: int
    optional: bool = False              # True: the block may or may not have it (Else)


@dataclass(frozen=True)
class BlockRule:
    """The records of a block, at the opener's indent unless said otherwise.

    head_body   the opener is followed by a body at indent + 1 (a branch, a loop) before the first section.
    sections    the records that open the next bodies, in order.
    closer      the record that ends the block.
    Every body (the head body and the body of each section) is one indent deeper and ends with a code 0
    line, as the editor writes it (so an empty body is just that line).
    """
    head_body: bool
    sections: tuple
    closer: int


def _flag(params: Sequence, i: int) -> bool:
    return i < len(params) and params[i] is True


def block_rule(code: int, params: Sequence) -> BlockRule | None:
    """The block rule of a command, or None when this command opens no block (also when its parameters are
    too odd to say, in which case the structure around it will not match and the list is kept raw)."""
    if not isinstance(params, (list, tuple)):
        return None
    if code == 111:                                         # Conditional Branch, with an optional Else
        return BlockRule(True, (Section(411, optional=True),), 412)
    if code == 112:                                         # Loop
        return BlockRule(True, (), 413)
    if code == 102:                                         # Show Choices: [choices, cancelType, ...]
        if not params or not isinstance(params[0], list):
            return None
        sections = [Section(402) for _ in params[0]]        # one "When [choice]" per choice
        if len(params) > 1 and type(params[1]) is int and params[1] == -2:
            sections.append(Section(403))                   # cancel type "Branch": "When Cancel"
        return BlockRule(False, tuple(sections), 404)
    if code == 301:                                         # Battle Processing: [designation, troop, canEscape, canLose]
        if not (_flag(params, 2) or _flag(params, 3)):
            return None                                     # no branches at all: a plain command
        sections = [Section(601)]
        if _flag(params, 2):
            sections.append(Section(602))
        if _flag(params, 3):
            sections.append(Section(603))
        return BlockRule(False, tuple(sections), 604)
    return None

