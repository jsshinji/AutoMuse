@echo off
cd /d %~dp0

uv run uvicorn app.main:app --port 18080

pause