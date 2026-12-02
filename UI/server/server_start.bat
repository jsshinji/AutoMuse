@echo off
cd /d %~dp0

if not exist ..\web\dist\index.html (
  echo [UI] web app is not built yet. Run "npm install" and "npm run build" in UI\web first.
)

uv run python -m tan_ui

pause
