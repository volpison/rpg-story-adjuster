@echo off
rem Starts the window (needs PySide6: pip install PySide6). Optional: give a project folder.
rem No "cd": a relative project folder is read from where you started this file.
set "PYTHONPATH=%~dp0;%PYTHONPATH%"
python -m rpg_story_window %*
