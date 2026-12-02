"""The deployment check, with every probe faked: no network, no database.

Each scenario is one thing a fresh machine can be missing. The last tests make
sure every message a check can produce has text in every language.
"""

from __future__ import annotations

import json
import shutil
import string
from collections.abc import Callable
from pathlib import Path
from typing import Any

import httpx
import pytest

from app.infra.config_editor import i18n, preflight
from app.infra.config_editor.editor import EXAMPLE_PATH, load


_BACKEND = Path(__file__).resolve().parents[1] / "backend"
_CONTEXT_EXAMPLE = _BACKEND / "config" / "tension_driver_context.example.json"

_RECOMMENDER = "http://127.0.0.1:18090"
_TENSION = "http://127.0.0.1:18081"
_BACKEND_URL = "http://127.0.0.1:18080"

# Every check id and message the scenarios below produced, for the locale test.
_PRODUCED: list[preflight.Check] = []


@pytest.fixture
def base_dir(tmp_path: Path) -> Path:
    """A backend directory with everything in place."""

    (tmp_path / "config").mkdir()
    shutil.copyfile(_CONTEXT_EXAMPLE, tmp_path / "config" / "tension_driver_context.example.json")
    shutil.copyfile(_CONTEXT_EXAMPLE, tmp_path / "config" / "tension_driver_context.json")
    (tmp_path / "backend_start.bat").write_text(
        "uv run uvicorn app.main:app --port 18080\n", encoding="utf-8"
    )
    return tmp_path


def _services(
    *,
    recommender: bool = True,
    tension: bool = True,
    backend: bool = False,
    token: dict | int | None = None,
) -> Callable[[httpx.Request], httpx.Response]:
    token = {"available": True, "access_token": "t"} if token is None else token

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.startswith(_RECOMMENDER) and recommender:
            if request.url.path == "/v1/spotify/player-token":
                if isinstance(token, int):
                    return httpx.Response(token)
                return httpx.Response(200, json=token)
            return httpx.Response(404)
        if url.startswith(_TENSION) and tension and request.url.path == "/healthz":
            return httpx.Response(200, json={"status": "ok"})
        if url.startswith(_BACKEND_URL) and backend:
            return httpx.Response(200, json={"status": "ok"})
        raise httpx.ConnectError("refused", request=request)

    return handler


def _run(
    base_dir: Path,
    *,
    handler: Callable[[httpx.Request], httpx.Response] | None = None,
    tcp: bool = True,
    database: Callable[[Any, float], list[str] | None] = lambda url, timeout: ["head1"],
    **overrides: str,
) -> dict[str, list[preflight.Check]]:
    raw = {**load(EXAMPLE_PATH).values(), **overrides}
    client = httpx.Client(transport=httpx.MockTransport(handler or _services()))
    checks = preflight.run(
        raw,
        base_dir=base_dir,
        client=client,
        tcp=lambda host, port, timeout: tcp,
        database_probe=database,
        heads=lambda _: ("head1",),
    )
    _PRODUCED.extend(checks)
    grouped: dict[str, list[preflight.Check]] = {}
    for check in checks:
        grouped.setdefault(check.id, []).append(check)
    return grouped


def _one(result: dict[str, list[preflight.Check]], check_id: str) -> preflight.Check:
    (check,) = result[check_id]
    return check


def test_a_ready_machine_passes(base_dir: Path) -> None:
    result = _run(base_dir, handler=_services(backend=True))
    statuses = {check.id: check.status for checks in result.values() for check in checks}
    assert statuses == {check_id: "ok" for check_id in preflight.CHECK_IDS}
    assert list(result) == list(preflight.CHECK_IDS)


class TestDatabase:
    def test_not_running(self, base_dir: Path) -> None:
        check = _one(_run(base_dir, tcp=False), "database")
        assert (check.status, check.message, check.fix) == ("error", "db_unreachable", "db_start")
        assert check.params["database"] == "eos_music" and check.params["port"] == "5432"

    def test_password_never_reaches_the_params(self, base_dir: Path) -> None:
        url = "postgresql+asyncpg://admin:hunter2@db:6543/other"
        check = _one(_run(base_dir, tcp=False, DATABASE_URL=url), "database")
        assert check.params["user"] == "admin" and check.params["port"] == "6543"
        assert "hunter2" not in json.dumps(dict(check.params))

    @pytest.mark.parametrize(
        ("kind", "message", "fix"),
        [
            ("missing", "db_missing", "db_create"),
            ("auth", "db_auth", None),
            ("failed", "db_failed", None),
        ],
    )
    def test_probe_failures(self, base_dir: Path, kind: str, message: str, fix: str | None) -> None:
        def probe(url: Any, timeout: float) -> list[str] | None:
            raise preflight.DatabaseProbeError(kind, "detail")  # type: ignore[arg-type]

        check = _one(_run(base_dir, database=probe), "database")
        assert (check.status, check.message, check.fix) == ("error", message, fix)

    def test_not_migrated(self, base_dir: Path) -> None:
        check = _one(_run(base_dir, database=lambda url, timeout: None), "database")
        assert (check.status, check.message, check.fix) == (
            "warning",
            "db_not_migrated",
            "db_migrate",
        )

    def test_behind(self, base_dir: Path) -> None:
        check = _one(_run(base_dir, database=lambda url, timeout: ["old"]), "database")
        assert check.message == "db_behind"
        assert (check.params["current"], check.params["head"]) == ("old", "head1")

    def test_unparseable_url(self, base_dir: Path) -> None:
        check = _one(_run(base_dir, DATABASE_URL="not a url"), "database")
        assert (check.status, check.message) == ("error", "db_bad_url")

    def test_other_drivers_are_skipped(self, base_dir: Path) -> None:
        check = _one(_run(base_dir, DATABASE_URL="sqlite:///x.db"), "database")
        assert check.status == "skipped"


def test_recommender_down_also_skips_the_spotify_check(base_dir: Path) -> None:
    result = _run(base_dir, handler=_services(recommender=False))
    assert _one(result, "recommender").message == "unreachable"
    assert _one(result, "recommender").status == "error"
    assert _one(result, "spotify").status == "skipped"


class TestSpotify:
    def test_not_logged_in_is_an_error_once_the_loops_need_it(self, base_dir: Path) -> None:
        handler = _services(token={"available": False})
        quiet = _one(_run(base_dir, handler=handler), "spotify")
        loops = _one(
            _run(base_dir, handler=handler, PLAYBACK_OBSERVATION_ENABLED="true"), "spotify"
        )
        assert (quiet.status, loops.status) == ("warning", "error")
        assert loops.fix == "spotify_login"
        assert loops.params["login_url"] == (
            f"{_BACKEND_URL}/poc/music/player/login?driver_id=driver_001"
        )

    def test_a_static_token_alone_is_flagged(self, base_dir: Path) -> None:
        handler = _services(token={"available": False})
        check = _one(_run(base_dir, handler=handler, SPOTIFY_TOKEN="static"), "spotify")
        assert (check.status, check.message) == ("warning", "spotify_static_only")
        assert "static" not in json.dumps(dict(check.params))

    def test_wrong_service_behind_the_url(self, base_dir: Path) -> None:
        check = _one(_run(base_dir, handler=_services(token=404)), "spotify")
        assert check.message == "spotify_endpoint_missing"


class TestTension:
    def test_one_check_when_both_keys_name_the_same_service(self, base_dir: Path) -> None:
        (check,) = _run(base_dir)["tension"]
        assert check.params["keys"] == "OBSERVATION_TENSION_BASE_URL, TENSION_API_BASE_URL"

    def test_two_urls_two_checks(self, base_dir: Path) -> None:
        checks = _run(base_dir, TENSION_API_BASE_URL="http://127.0.0.1:19999")["tension"]
        assert [check.status for check in checks] == ["ok", "info"]

    def test_down_matters_only_when_something_reads_it(self, base_dir: Path) -> None:
        handler = _services(tension=False)
        idle = _one(_run(base_dir, handler=handler), "tension")
        used = _one(_run(base_dir, handler=handler, PLAYBACK_OBSERVATION_ENABLED="true"), "tension")
        assert (idle.status, used.status) == ("info", "error")


class TestDriverContext:
    def test_missing_file(self, base_dir: Path) -> None:
        (base_dir / "config" / "tension_driver_context.json").unlink()
        idle = _one(_run(base_dir), "driver_context")
        used = _one(_run(base_dir, TENSION_BRIDGE_ENABLED="true"), "driver_context")
        assert (idle.status, used.status) == ("warning", "error")
        assert used.fix == "driver_context_copy"
        assert used.params["path"] == str(base_dir / "config" / "tension_driver_context.json")

    def test_invalid_file(self, base_dir: Path) -> None:
        (base_dir / "config" / "tension_driver_context.json").write_text("{", encoding="utf-8")
        check = _one(_run(base_dir), "driver_context")
        assert (check.status, check.message) == ("error", "driver_context_invalid")

    def test_send_mode_needs_a_send_ready_context(self, base_dir: Path) -> None:
        # The example has an empty fusion_to_stress, fine for dry-run only.
        dry = _one(_run(base_dir, TENSION_BRIDGE_ENABLED="true"), "driver_context")
        send = _one(
            _run(base_dir, TENSION_BRIDGE_ENABLED="true", TENSION_BRIDGE_DRY_RUN="false"),
            "driver_context",
        )
        assert dry.status == "ok"
        assert (send.status, send.message) == ("error", "driver_context_not_send_ready")

    def test_driver_id_must_match_the_spotify_default(self, base_dir: Path) -> None:
        check = _one(_run(base_dir, SPOTIFY_DEFAULT_DRIVER_ID="driver_002"), "driver_context")
        assert check.message == "driver_context_driver_mismatch"


class TestLauncher:
    def test_reload_with_the_loops_is_an_error(self, base_dir: Path) -> None:
        (base_dir / "backend_start.bat").write_text(
            "uv run uvicorn app.main:app --reload --port 18080\n", encoding="utf-8"
        )
        idle = _one(_run(base_dir), "launcher")
        loops = _one(_run(base_dir, PLAYBACK_OBSERVATION_ENABLED="true"), "launcher")
        assert idle.status == "ok"
        assert (loops.status, loops.message) == ("error", "launcher_reload")

    def test_port_must_match_the_backend_url(self, base_dir: Path) -> None:
        check = _one(_run(base_dir, MUSIC_BACKEND_BASE_URL="http://127.0.0.1:9000"), "launcher")
        assert check.message == "launcher_port_mismatch"
        assert (check.params["port"], check.params["expected"]) == ("18080", "9000")

    def test_missing_launcher_is_skipped(self, base_dir: Path) -> None:
        (base_dir / "backend_start.bat").unlink()
        assert _one(_run(base_dir), "launcher").status == "skipped"


def test_backend_not_running_is_only_information(base_dir: Path) -> None:
    check = _one(_run(base_dir), "backend")
    assert (check.status, check.message, check.fix) == (
        "info",
        "backend_not_running",
        "backend_start",
    )


def test_a_crashing_check_does_not_hide_the_others(base_dir: Path) -> None:
    def broken(url: Any, timeout: float) -> list[str] | None:
        raise RuntimeError("boom")

    result = _run(base_dir, database=broken)
    check = _one(result, "database")
    assert (check.status, check.message) == ("error", "check_crashed")
    assert "boom" in check.params["detail"]
    assert set(result) == set(preflight.CHECK_IDS)


def test_worst_status() -> None:
    def check(status: str) -> preflight.Check:
        return preflight.Check("backend", status, "x")  # type: ignore[arg-type]

    assert preflight.worst([check("ok"), check("warning"), check("info")]) == "warning"
    assert preflight.worst([]) == "ok"


# Runs last in this module, after the scenarios above filled _PRODUCED.
@pytest.mark.parametrize("language", i18n.LANGUAGES)
def test_every_produced_message_has_text(language: str) -> None:
    assert _PRODUCED, "the scenarios did not run first"
    for check in _PRODUCED:
        for path in (
            f"preflight.check.{check.id}",
            f"preflight.status.{check.status}",
            f"preflight.msg.{check.message}",
            *([f"preflight.fix.{check.fix}"] if check.fix else []),
        ):
            assert i18n.has(language, path), f"{language} {path}"
            text = i18n.t(language, path)
            fields = {name for _, name, _, _ in string.Formatter().parse(text) if name}
            missing = fields - set(check.params)
            assert not missing, f"{language} {path} needs {missing}"


def test_every_check_id_has_text() -> None:
    for language in i18n.LANGUAGES:
        for check_id in preflight.CHECK_IDS:
            assert i18n.has(language, f"preflight.check.{check_id}")
        for status in preflight.STATUSES:
            assert i18n.has(language, f"preflight.status.{status}")
