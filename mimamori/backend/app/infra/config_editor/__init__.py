"""Editing ``backend/.env`` safely, independent of any UI.

``tools/settings_ui.py`` is a thin Gradio layer over this package. Everything
that decides what may be written -- validation, locking, formatting, backups --
lives here so it can be tested without a browser.
"""
