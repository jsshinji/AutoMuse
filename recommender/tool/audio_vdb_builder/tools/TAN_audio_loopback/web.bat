@echo off
rem One-click startup, web console at http://127.0.0.1:8765
rem Usage:
rem   web.bat
rem   web.bat --port 9000
rem   web.bat --split --no-browser
rem
rem Double-click works. Press Ctrl+C in this window to stop the server.

setlocal enabledelayedexpansion
cd /d "%~dp0"

rem Hold the window open only when launched by double-click, not from a console.
rem Pure batch substring test on purpose: an external `find` can be shadowed by
rem the Unix one when this runs with Git Bash on PATH.
set "KEEPOPEN="
if not "!cmdcmdline!" == "!cmdcmdline:%~nx0=!" set "KEEPOPEN=1"

uv --version >nul 2>nul
if errorlevel 1 (
    echo uv was not found. Install it with:
    echo   irm https://astral.sh/uv/install.ps1 ^| iex
    goto :done
)

uv run webui.py %*

:done
if defined KEEPOPEN pause
endlocal
