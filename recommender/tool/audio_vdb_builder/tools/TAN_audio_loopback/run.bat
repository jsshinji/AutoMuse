@echo off
rem One-click startup, console mode with global hotkeys.
rem Usage:
rem   run.bat
rem   run.bat --list
rem   run.bat --split
rem
rem Double-click works: the window stays open afterwards so you can read errors.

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

uv run loopback_rec.py %*

:done
if defined KEEPOPEN pause
endlocal
