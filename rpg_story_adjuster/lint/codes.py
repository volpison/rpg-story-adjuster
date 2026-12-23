"""The command codes and trigger numbers the lint rules read (the standard engine, nothing guessed)."""
from __future__ import annotations



SHOW_PICTURE, ERASE_PICTURE = 231, 235


CONTROL_SWITCHES, CONTROL_VARIABLES, CONTROL_SELF_SWITCH = 121, 122, 123


ERASE_EVENT, TRANSFER_PLAYER, GAME_OVER, RETURN_TO_TITLE = 214, 201, 353, 354


COMMON_EVENT, SCRIPT, SCRIPT_MORE, PLUGIN_COMMAND = 117, 355, 655, 357


AUTORUN, PARALLEL = 3, 4                                  # the trigger numbers of an event page


COMMON_AUTORUN, COMMON_PARALLEL = 1, 2                    # the trigger numbers of a common event


CHANGE_ITEMS, CHANGE_PARTY_MEMBER = 126, 129


BREAK_LOOP, EXIT_EVENT, JUMP_TO_LABEL = 113, 115, 119   # commands after which the next lines may not run


PLAY_BGM, FADEOUT_BGM, SAVE_BGM, REPLAY_BGM = 241, 242, 243, 244
