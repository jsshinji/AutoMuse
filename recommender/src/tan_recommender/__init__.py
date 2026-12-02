"""TAN recommender service package.

Configuration is read by ``infrastructure.settings`` (pydantic-settings), which
loads the project .env itself, below real environment variables. Do not call
``load_dotenv`` here: under ``uvicorn --reload`` the reloader process imports
this package too, and whatever it copies into ``os.environ`` is inherited by
every restarted worker -- where it outranks the .env file, so edits to .env
would never take effect on reload.
"""
