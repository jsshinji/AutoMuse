@echo off
cd /d %~dp0

uv run --extra clap python scripts\serve_clap_embeddings.py

pause
