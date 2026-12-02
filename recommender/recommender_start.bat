@echo off
cd /d %~dp0

uv run python -m uvicorn tan_recommender.app.main:app --host 127.0.0.1 --port 18090 --reload --reload-include .env

pause
