@echo off
cd /d %~dp0

set "PYTHONPATH=%CD%;%PYTHONPATH%"
uv run python .\tools\tension_bridge.py --dry-run

pause
