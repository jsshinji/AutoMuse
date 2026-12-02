@echo off
cd /d %~dp0

set "PYTHONPATH=%CD%;%PYTHONPATH%"
echo Settings editor: http://127.0.0.1:17861
uv run python .\tools\settings_ui.py

pause
