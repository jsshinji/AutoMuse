"""Deployment readiness: whether what ``.env`` points at actually exists.

The editor can make ``.env`` valid, but a fresh deployment also needs things
the file only names: a PostgreSQL that is running and migrated, the driver
context JSON the tension bridge loads, a reachable TAN_recommender and
TAN_tension, a Spotify login for the driver, and a launcher that suits the
background loops. Each check here looks at one of them from this machine and,
when it fails, says what to run (see docs/guides/operation_guide_jp.md).

The checks read the *candidate* configuration -- the form, saved or not -- so
a new machine can be checked before its first save. They only read: nothing
here starts a container, migrates a database or copies a file.

Text lives in the locales under ``preflight``; a :class:`Check` carries only
locale keys and parameters.
"""

from __future__ import annotations

import asyncio
import re
import socket
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import httpx

from app.infra.config_editor.validation import typed_values


BACKEND_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_TIMEOUT_SEC = 2.0
POSTGRES_CONTAINER = "eos-postgres"
DRIVER_CONTEXT_EXAMPLE = Path("config/tension_driver_context.example.json")

Status = Literal["ok", "info", "warning", "error", "skipped"]
STATUSES: tuple[Status, ...] = ("error", "warning", "info", "ok", "skipped")

CHECK_IDS: tuple[str, ...] = (
    "database",
    "recommender",
    "spotify",
    "tension",
    "driver_context",
    "launcher",
    "backend",
)


@dataclass(frozen=True)
class Check:
    id: str  # preflight.check.<id>
    status: Status
    message: str  # preflight.msg.<message>
    params: Mapping[str, str] = field(default_factory=dict)
    fix: str | None = None  # preflight.fix.<fix>, formatted with the same params


class DatabaseProbeError(RuntimeError):
    """The database answered, but not with a usable ``alembic_version``."""

    def __init__(self, kind: Literal["missing", "auth", "failed"], detail: str = "") -> None:
        super().__init__(detail or kind)
        self.kind = kind
        self.detail = detail


# (url without the SQLAlchemy driver suffix, timeout) -> alembic revisions in
# the database, or None when the table does not exist yet.
DatabaseProbe = Callable[[Any, float], "list[str] | None"]


# ---------------------------------------------------------------------------
# Probes. Injected so the tests need no network.
# ---------------------------------------------------------------------------


def tcp_open(host: str, port: int, timeout: float) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


async def _read_alembic_version(url: Any, timeout: float) -> list[str] | None:
    import asyncpg

    try:
        connection = await asyncpg.connect(
            user=url.username,
            password=url.password,
            host=url.host or "localhost",
            port=url.port or 5432,
            database=url.database,
            timeout=timeout,
        )
    except asyncpg.InvalidCatalogNameError as exc:
        raise DatabaseProbeError("missing", str(exc)) from exc
    except (
        asyncpg.InvalidPasswordError,
        asyncpg.InvalidAuthorizationSpecificationError,
    ) as exc:
        raise DatabaseProbeError("auth", str(exc)) from exc
    try:
        exists = await connection.fetchval("SELECT to_regclass('public.alembic_version')")
        if exists is None:
            return None
        rows = await connection.fetch("SELECT version_num FROM alembic_version")
        return [row["version_num"] for row in rows]
    finally:
        await connection.close()


def read_alembic_version(url: Any, timeout: float) -> list[str] | None:
    try:
        return asyncio.run(_read_alembic_version(url, timeout))
    except DatabaseProbeError:
        raise
    except Exception as exc:  # noqa: BLE001 - reported, never raised to the UI
        raise DatabaseProbeError("failed", f"{type(exc).__name__}: {exc}") from exc


def alembic_heads(base_dir: Path) -> tuple[str, ...]:
    """The head revisions of the migration scripts in this checkout."""

    from alembic.config import Config
    from alembic.script import ScriptDirectory

    config = Config(str(base_dir / "alembic.ini"))
    config.set_main_option("script_location", str(base_dir / "migrations"))
    return tuple(ScriptDirectory.from_config(config).get_heads())


# ---------------------------------------------------------------------------
# Checks
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class _Context:
    values: Mapping[str, Any]  # field name -> typed value
    base_dir: Path
    client: httpx.Client
    timeout: float
    tcp: Callable[[str, int, float], bool]
    database_probe: DatabaseProbe
    heads: Callable[[Path], Sequence[str]]


def _base(url: Any) -> str:
    return str(url or "").strip().rstrip("/")


def _get(ctx: _Context, url: str, **params: str) -> httpx.Response | None:
    """GET ``url``; ``None`` when nothing answered (refused, timed out, bad URL)."""

    try:
        return ctx.client.get(url, params=params or None, timeout=ctx.timeout)
    except (httpx.HTTPError, ValueError):
        return None


def check_database(ctx: _Context) -> Check:
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import ArgumentError

    raw = str(ctx.values["database_url"] or "")
    try:
        url = make_url(raw)
    except (ArgumentError, ValueError):
        return Check("database", "error", "db_bad_url")
    if not url.drivername.startswith("postgresql"):
        return Check("database", "skipped", "db_not_postgres", {"driver": url.drivername})

    port = url.port or 5432
    params = {
        "host": url.host or "localhost",
        "port": str(port),
        "database": url.database or "",
        "user": url.username or "",
        "container": POSTGRES_CONTAINER,
    }
    if not ctx.tcp(params["host"], port, ctx.timeout):
        return Check("database", "error", "db_unreachable", params, "db_start")
    try:
        versions = ctx.database_probe(url, ctx.timeout)
    except DatabaseProbeError as exc:
        detail = {**params, "detail": exc.detail}
        if exc.kind == "missing":
            return Check("database", "error", "db_missing", detail, "db_create")
        if exc.kind == "auth":
            return Check("database", "error", "db_auth", detail)
        return Check("database", "error", "db_failed", detail)

    heads = tuple(ctx.heads(ctx.base_dir))
    head_text = ", ".join(heads)
    if not versions:
        return Check(
            "database", "warning", "db_not_migrated", {**params, "head": head_text}, "db_migrate"
        )
    current = ", ".join(versions)
    if set(versions) == set(heads):
        return Check("database", "ok", "db_at_head", {**params, "revision": current})
    return Check(
        "database",
        "warning",
        "db_behind",
        {**params, "current": current, "head": head_text},
        "db_migrate",
    )


def check_recommender(ctx: _Context) -> Check:
    url = _base(ctx.values["recommender_base_url"])
    response = _get(ctx, f"{url}/")
    if response is None:
        return Check("recommender", "error", "unreachable", {"url": url}, "recommender_start")
    return Check("recommender", "ok", "reachable", {"url": url, "code": str(response.status_code)})


def check_spotify(ctx: _Context) -> Check:
    values = ctx.values
    driver = str(values["spotify_default_driver_id"])
    backend = _base(values["music_backend_base_url"])
    prefix = str(values["api_prefix"] or "").rstrip("/")
    params = {
        "driver": driver,
        "login_url": f"{backend}{prefix}/player/login?driver_id={driver}",
    }
    # The loops poll the driver's player, so without a login they cannot run.
    severity: Status = "error" if values["playback_observation_enabled"] else "warning"
    static_token = bool(values["spotify_token"])

    url = _base(values["recommender_base_url"])
    response = _get(ctx, f"{url}/v1/spotify/player-token", driver_id=driver)
    if response is None:
        return Check("spotify", "skipped", "spotify_needs_recommender", params)
    if response.status_code == 404:
        return Check("spotify", "warning", "spotify_endpoint_missing", params)
    available = False
    if response.is_success:
        try:
            payload = response.json()
        except ValueError:
            payload = None
        available = isinstance(payload, dict) and bool(payload.get("available"))
    if available:
        return Check("spotify", "ok", "spotify_logged_in", params)
    if static_token:
        return Check("spotify", "warning", "spotify_static_only", params, "spotify_login")
    return Check("spotify", severity, "spotify_not_logged_in", params, "spotify_login")


def check_tension(ctx: _Context) -> list[Check]:
    values = ctx.values
    # The backend's observation loop and the standalone bridge each have their
    # own URL key; usually both name the same TAN_tension.
    consumers = (
        (
            "OBSERVATION_TENSION_BASE_URL",
            values["observation_tension_base_url"],
            values["playback_observation_enabled"],
        ),
        ("TENSION_API_BASE_URL", values["tension_api_base_url"], values["tension_bridge_enabled"]),
    )
    targets: dict[str, tuple[list[str], bool]] = {}
    for key, url, enabled in consumers:
        keys, needed = targets.get(_base(url), ([], False))
        targets[_base(url)] = ([*keys, key], needed or bool(enabled))

    checks: list[Check] = []
    for url, (keys, needed) in targets.items():
        params = {"url": url, "keys": ", ".join(keys)}
        response = _get(ctx, f"{url}/healthz")
        if response is None:
            # Unreachable is only a problem once something reads from it.
            status: Status = "error" if needed else "info"
            checks.append(Check("tension", status, "tension_unreachable", params, "tension_start"))
        elif not response.is_success:
            checks.append(
                Check(
                    "tension",
                    "warning",
                    "http_status",
                    {**params, "code": str(response.status_code)},
                )
            )
        else:
            checks.append(Check("tension", "ok", "tension_ok", params))
    return checks


def check_driver_context(ctx: _Context) -> Check:
    from app.integrations.tension_config import TensionConfigError, load_tension_driver_context

    values = ctx.values
    configured = Path(values["tension_driver_context_file"])
    # Every launcher (tension_bridge_start.bat, the probe) runs from backend/.
    path = configured if configured.is_absolute() else ctx.base_dir / configured
    example = ctx.base_dir / DRIVER_CONTEXT_EXAMPLE
    params = {"path": str(path), "example": str(example)}
    enabled = bool(values["tension_bridge_enabled"])

    if not path.exists():
        status: Status = "error" if enabled else "warning"
        return Check(
            "driver_context", status, "driver_context_missing", params, "driver_context_copy"
        )
    try:
        context = load_tension_driver_context(path)
    except TensionConfigError as exc:
        cause = exc.__cause__
        detail = f"{exc}" + (f" ({type(cause).__name__})" if cause else "")
        return Check(
            "driver_context", "error", "driver_context_invalid", {**params, "detail": detail}
        )

    params = {**params, "driver": context.driver_id}
    if enabled and not values["tension_bridge_dry_run"]:
        try:
            context.validate_send_ready()
        except TensionConfigError as exc:
            return Check(
                "driver_context",
                "error",
                "driver_context_not_send_ready",
                {**params, "detail": str(exc)},
            )
    default_driver = str(values["spotify_default_driver_id"])
    if context.driver_id != default_driver:
        return Check(
            "driver_context",
            "warning",
            "driver_context_driver_mismatch",
            {**params, "default_driver": default_driver},
        )
    return Check("driver_context", "ok", "driver_context_ok", params)


_PORT_ARG = re.compile(r"--port[\s=]+(\d+)")


def check_launcher(ctx: _Context) -> Check:
    values = ctx.values
    path = ctx.base_dir / "backend_start.bat"
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return Check("launcher", "skipped", "launcher_missing", {"path": str(path)})
    params = {"path": str(path)}

    loops = bool(values["playback_observation_enabled"])
    if loops and ("--reload" in text or "--workers" in text):
        return Check("launcher", "error", "launcher_reload", params, "launcher_reload")

    match = _PORT_ARG.search(text)
    port = int(match.group(1)) if match else 8000
    backend_url = httpx.URL(_base(values["music_backend_base_url"]))
    expected = backend_url.port or (443 if backend_url.scheme == "https" else 80)
    if port != expected:
        return Check(
            "launcher",
            "warning",
            "launcher_port_mismatch",
            {**params, "port": str(port), "expected": str(expected)},
        )
    return Check("launcher", "ok", "launcher_ok", {**params, "port": str(port)})


def check_backend(ctx: _Context) -> Check:
    url = _base(ctx.values["music_backend_base_url"])
    response = _get(ctx, f"{url}/healthz")
    if response is None:
        return Check("backend", "info", "backend_not_running", {"url": url}, "backend_start")
    if not response.is_success:
        return Check(
            "backend", "warning", "http_status", {"url": url, "code": str(response.status_code)}
        )
    return Check("backend", "ok", "backend_running", {"url": url})


_CHECKS: tuple[Callable[[_Context], Check | list[Check]], ...] = (
    check_database,
    check_recommender,
    check_spotify,
    check_tension,
    check_driver_context,
    check_launcher,
    check_backend,
)


def run(
    raw: Mapping[str, str | None],
    *,
    base_dir: Path = BACKEND_ROOT,
    timeout: float = DEFAULT_TIMEOUT_SEC,
    client: httpx.Client | None = None,
    tcp: Callable[[str, int, float], bool] = tcp_open,
    database_probe: DatabaseProbe = read_alembic_version,
    heads: Callable[[Path], Sequence[str]] = alembic_heads,
) -> list[Check]:
    """Run every check against ``raw`` (upper-case key -> raw ``.env`` value).

    The checks run in parallel, so the whole run takes about one ``timeout``
    even when everything is down. Results keep the order of :data:`CHECK_IDS`.
    """

    own_client = client is None
    client = client or httpx.Client(follow_redirects=False)
    ctx = _Context(
        values=typed_values(raw),
        base_dir=base_dir,
        client=client,
        timeout=timeout,
        tcp=tcp,
        database_probe=database_probe,
        heads=heads,
    )

    def guarded(check: Callable[[_Context], Check | list[Check]]) -> list[Check]:
        try:
            result = check(ctx)
        except Exception as exc:  # noqa: BLE001 - one broken check must not hide the rest
            name = check.__name__.removeprefix("check_")
            return [
                Check(name, "error", "check_crashed", {"detail": f"{type(exc).__name__}: {exc}"})
            ]
        return result if isinstance(result, list) else [result]

    try:
        with ThreadPoolExecutor(max_workers=len(_CHECKS)) as pool:
            results = list(pool.map(guarded, _CHECKS))
    finally:
        if own_client:
            client.close()
    return [check for group in results for check in group]


def worst(checks: Sequence[Check]) -> Status:
    for status in STATUSES:
        if any(check.status == status for check in checks):
            return status
    return "ok"
