@echo off
cd /d %~dp0

set "PYTHONPATH=%CD%;%PYTHONPATH%"
uv run python .\tools\mock_event_trigger_ui.py

pause
