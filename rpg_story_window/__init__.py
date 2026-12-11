"""The window of rpg-story-adjuster (PySide6). A separate package: the core (`rpg_story_adjuster`) never imports it
and never imports Qt. `viewmodel.py` is pure (what the window shows, as data) and is tested everywhere;
`window.py` and `__main__.py` need PySide6 and are checked by `smoke_test_qt.py`, run by hand on a machine that has it."""
