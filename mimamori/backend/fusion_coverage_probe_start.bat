@echo off
cd /d %~dp0

set "PYTHONPATH=%CD%;%PYTHONPATH%"
uv run python .\tools\fusion_coverage_probe.py --duration-min 30

pause
