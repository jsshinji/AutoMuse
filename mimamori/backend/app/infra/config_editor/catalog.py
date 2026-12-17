"""The editable fields, collected from the settings classes that read ``.env``.

The settings classes are the single source of truth: types, defaults and bounds
come from pydantic, grouping and risk from the :class:`~app.infra.settings_meta.Ui`
marker on each field.
"""

from __future__ import annotations

import types
import typing
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from annotated_types import Ge, Gt, Le, Lt
from pydantic import TypeAdapter
from pydantic_settings import BaseSettings

from app.infra.settings import Settings
from app.infra.settings_meta import Process, Ui
from app.integrations.tension_config import TensionBridgeSettings


# Both classes read the same backend/.env: the backend reads Settings, the
# standalone tension bridge and Fusion probe read TensionBridgeSettings.
SETTINGS_CLASSES: tuple[type[BaseSettings], ...] = (Settings, TensionBridgeSettings)

_DEFAULT_RESTART: dict[type[BaseSettings], tuple[Process, ...]] = {
    Settings: ("backend",),
    TensionBridgeSettings: ("tension_bridge",),
}

GROUP_ORDER: tuple[str, ...] = (
    "run_mode",
    "base",
    "spotify",
    "recommender",
    "tension_bridge",
    "observation",
    "forward",
    "intervention",
    "runtime",
)

# Keys the settings classes no longer read. An old .env may still set them, so
# the editor names them as safe to delete rather than as typos. The value is
# the ``retired.<id>`` text that says why.
RETIRED_KEYS: dict[str, str] = {
    # TAN_recommender runs the Spotify OAuth flow; the redirect URI that must
    # match the Spotify dashboard is the one in its own .env.
    "SPOTIFY_REDIRECT_URI": "spotify_oauth_in_recommender",
    # The OAuth client credentials and the accounts endpoint live in
    # TAN_recommender's .env for the same reason.
    "SPOTIFY_ACCOUNTS_BASE_URL": "spotify_credentials_in_recommender",
    "SPOTIFY_CLIENT_ID": "spotify_credentials_in_recommender",
    "SPOTIFY_CLIENT_SECRET": "spotify_credentials_in_recommender",
    # Defined in an early version and never read by anything.
    "APP_ENV": "never_read",
    "REDIS_URL": "never_read",
    "LLM_BASE_URL": "never_read",
    "RECOMMENDER_STORE_MODE": "never_read",
}

Kind = Literal["bool", "int", "float", "str"]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    owner: type[BaseSettings]
    annotation: Any
    default: Any
    kind: Kind
    optional: bool
    ui: Ui
    restart: tuple[Process, ...]
    minimum: float | None = None
    maximum: float | None = None

    @property
    def key(self) -> str:
        """The ``.env`` key. pydantic-settings matches it case-insensitively."""

        return self.name.upper()

    @property
    def is_secret(self) -> bool:
        return self.ui.tier == "secret"

    @property
    def is_locked(self) -> bool:
        return self.ui.locked is not None

    def coerce(self, raw: str | None) -> Any:
        """Parse an ``.env`` string the way the settings class would.

        ``None`` (the key is absent, or written without ``=``) means the
        default applies. Raises ``pydantic.ValidationError`` on bad input.
        """

        if raw is None:
            return self.default
        return _adapter(self.annotation).validate_python(raw)

    def default_text(self) -> str:
        return format_value(self, self.default)


@lru_cache(maxsize=None)
def _adapter(annotation: Any) -> TypeAdapter[Any]:
    return TypeAdapter(annotation)


def _unwrap_optional(annotation: Any) -> tuple[Any, bool]:
    origin = typing.get_origin(annotation)
    if origin in (typing.Union, types.UnionType):
        args = [arg for arg in typing.get_args(annotation) if arg is not type(None)]
        if len(args) == 1 and len(typing.get_args(annotation)) == 2:
            return args[0], True
    return annotation, False


def _kind(annotation: Any) -> Kind:
    if annotation is bool:
        return "bool"
    if annotation is int:
        return "int"
    if annotation is float:
        return "float"
    return "str"


def _bounds(metadata: list[Any]) -> tuple[float | None, float | None]:
    minimum = maximum = None
    for item in metadata:
        if isinstance(item, Ge):
            minimum = item.ge
        elif isinstance(item, Gt):
            minimum = item.gt
        elif isinstance(item, Le):
            maximum = item.le
        elif isinstance(item, Lt):
            maximum = item.lt
    return minimum, maximum


def format_value(spec: FieldSpec, value: Any) -> str:
    """Render a Python value as the text that would appear after ``KEY=``."""

    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if spec.kind == "int":
        return str(int(value))
    if spec.kind == "float":
        return repr(float(value))
    if isinstance(value, Path):
        return value.as_posix()
    return str(value)


@lru_cache(maxsize=1)
def fields() -> tuple[FieldSpec, ...]:
    specs: list[FieldSpec] = []
    seen: set[str] = set()
    for owner in SETTINGS_CLASSES:
        for name, info in owner.model_fields.items():
            if name in seen:
                raise RuntimeError(f"{name} is declared by more than one settings class")
            seen.add(name)
            ui = next((item for item in info.metadata if isinstance(item, Ui)), None)
            if ui is None:
                raise RuntimeError(f"{owner.__name__}.{name} has no Ui metadata")
            base, optional = _unwrap_optional(info.annotation)
            minimum, maximum = _bounds(info.metadata)
            specs.append(
                FieldSpec(
                    name=name,
                    owner=owner,
                    annotation=info.annotation,
                    default=info.default,
                    kind=_kind(base),
                    optional=optional,
                    ui=ui,
                    restart=ui.restart or _DEFAULT_RESTART[owner],
                    minimum=minimum,
                    maximum=maximum,
                )
            )
    return tuple(specs)


@lru_cache(maxsize=1)
def by_key() -> dict[str, FieldSpec]:
    return {spec.key: spec for spec in fields()}


def by_name(name: str) -> FieldSpec:
    return by_key()[name.upper()]


def in_group(group: str) -> tuple[FieldSpec, ...]:
    return tuple(spec for spec in fields() if spec.ui.group == group)
