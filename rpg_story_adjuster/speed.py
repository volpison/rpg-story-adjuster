"""Keep Python's cycle collector out of the way while a big project is read, walked or scanned.

Reading a game builds hundreds of thousands of small objects and keeps all of them. The collector looks for
cycles each time that many objects were made, and each look walks everything built so far, so on a real game
it took about half of the time (measured: reading and walking a synthetic 600,000-command project took 1.7 s
with it and 0.8 s without). None of the data built here has cycles, so there is nothing for it to find. The
collector is switched back on as it was when the function returns, also after an error.
"""
from __future__ import annotations

import functools
import gc


def without_gc(function):
    """Run `function` with the cycle collector off, and leave it as it was found (so calls can nest)."""
    @functools.wraps(function)
    def wrapper(*args, **kwargs):
        was_on = gc.isenabled()
        gc.disable()
        try:
            return function(*args, **kwargs)
        finally:
            if was_on:
                gc.enable()
    return wrapper
