"""``uv run python -m tan_ui`` starts the service on the configured host and port."""

import uvicorn

from tan_ui.app import create_app
from tan_ui.settings import get_settings


def main() -> None:
    settings = get_settings()
    uvicorn.run(create_app(settings), host=settings.host, port=settings.port)


if __name__ == "__main__":
    main()
