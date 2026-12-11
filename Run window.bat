@echo off
rem Starts the window (needs PySide6: pip install PySide6). Optional: give a project folder.
cd /d "%~dp0"
python -m rpg_story_window %*
