from __future__ import annotations

import os
from functools import lru_cache

from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()


class Settings(BaseModel):
    app_name: str = "API Test"
    app_host: str = "127.0.0.1"
    app_port: int = 8080

    session_secret: str = Field(default="change-me-in-env")

    spotify_client_id: str = ""
    spotify_client_secret: str = ""
    spotify_redirect_uri: str = "http://127.0.0.1:8080/auth/spotify/callback"
    spotify_scopes: str = (
        "user-read-recently-played "
        "user-library-read "
        "playlist-read-private "
        "playlist-read-collaborative "
        "user-top-read"
    )
    pg_dsn: str = "postgresql://music_app:music_app_pw@127.0.0.1:5431/music_reco"

    # LRCLIB requires clients to identify themselves with app name, version and
    # a homepage or email. Lrclib-App-Id is optional and only sent when set.
    lrclib_user_agent: str = (
        "TAN_recommender-lyric_vdb_builder v0.1.0 (https://github.com/jsshinji/TAN_recommender)"
    )
    lrclib_app_id: str = ""


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings(
        app_name=os.getenv("APP_NAME", "API Test"),
        app_host=os.getenv("APP_HOST", "127.0.0.1"),
        app_port=int(os.getenv("APP_PORT", "8080")),
        session_secret=os.getenv("SESSION_SECRET", "change-me-in-env"),
        spotify_client_id=os.getenv("SPOTIFY_CLIENT_ID", ""),
        spotify_client_secret=os.getenv("SPOTIFY_CLIENT_SECRET", ""),
        spotify_redirect_uri=os.getenv(
            "SPOTIFY_REDIRECT_URI",
            "http://127.0.0.1:8080/auth/spotify/callback",
        ),
        spotify_scopes=os.getenv(
            "SPOTIFY_SCOPES",
            (
                "user-read-recently-played "
                "user-library-read "
                "playlist-read-private "
                "playlist-read-collaborative "
                "user-top-read"
            ),
        ),
        pg_dsn=os.getenv(
            "PG_DSN",
            "postgresql://music_app:music_app_pw@127.0.0.1:5431/music_reco",
        ),
        lrclib_user_agent=os.getenv("LRCLIB_USER_AGENT", "").strip()
        or Settings.model_fields["lrclib_user_agent"].default,
        lrclib_app_id=os.getenv("LRCLIB_APP_ID", "").strip(),
    )
