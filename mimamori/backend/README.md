# EOS Music PoC Backend

`backend` is the cockpit-facing FastAPI service for the EOS Music PoC.

It is responsible for:

- receiving cockpit context and building `/poc/music/decision`
- proxying Spotify player login and player-token retrieval
- executing playback actions
- accepting observation feedback and forwarding recommendation feedback
- storing backend-side recommendation snapshots for the player test page

It is not responsible for:

- Spotify user-data sync
- recommender model rebuild
- collaborative-filtering internals
- recommendation-core implementation details

Those concerns belong to the recommender service, which lives next to this project
in the same monorepo ([`../../recommender/`](../../recommender/README.md)).

For backend local setup and runtime notes, see:

- [`../docs/guides/operation_guide_jp.md`](../docs/guides/operation_guide_jp.md) (Japanese)

## Run

1. Create and activate a Python virtual environment.
2. Install dependencies from `pyproject.toml`.
3. Start the backend:

```bash
uvicorn app.main:app --reload --port 18080
```

`--reload` is for code editing only. With playback observation or intervention
on, run a single worker without it — `backend_start.bat` already does
(`uv run uvicorn app.main:app --port 18080`).

## Environment Variables

- `APP_NAME` default `EOS Music PoC API`
- `APP_ENV` default `local`
- `API_PREFIX` default `/poc/music`
- `DATABASE_URL` example `postgresql+asyncpg://user:pass@localhost:5432/eos_music`
- `REDIS_URL` example `redis://localhost:6379/0`
- `LLM_BASE_URL` optional
- `SPOTIFY_BASE_URL` default `https://api.spotify.com/v1`
- `SPOTIFY_TOKEN` optional static fallback for backend playback
- `SPOTIFY_DEFAULT_DRIVER_ID` default `driver_001`
- `SPOTIFY_SCOPE` Spotify playback scopes
- `RECOMMENDER_STORE_MODE` default `memory_db_fallback`
- `RECOMMENDER_BASE_URL` default `http://127.0.0.1:18090`
- `RECOMMENDER_TIMEOUT_MS` default `3000`
- `AUTO_OBSERVATION_ENABLED` default `false` — when `true`, `player_test.html` auto-submits 30s/120s playback observations (inferred from the Spotify Web Playback SDK state) instead of requiring a manual click; the current value is exposed to the page via `GET /poc/music/player/config`

## Backend Endpoints

- `POST /poc/music/decision`
- `POST /poc/music/playback/execute`
- `POST /poc/music/observation/ingest`
- `POST /poc/music/player/resolve`
- `GET /poc/music/player/login`
- `GET /poc/music/player/callback`
- `GET /poc/music/player/token`
- `GET /poc/music/player/latest-recommendations`
- `GET /poc/music/player/config`
- `GET /poc/music/player/test`

## Player Integration

- `/player/login` redirects to the external recommender service Spotify OAuth flow
- `/player/token` proxies the recommender service player-token API
- `/player/latest-recommendations` reads the latest backend-side decision snapshot
- `/playback/execute` calls Spotify Player Web API when a token is available and keeps the mock fallback path otherwise

For real Web Playback SDK playback, configure the Spotify redirect URI on the recommender side as:

```text
http://127.0.0.1:18090/v1/spotify/callback
```

## Mock Event Trigger UI

For local PoC testing before the cockpit frontend is fixed:

```bash
pip install -e ".[mock-ui]"
python tools/mock_event_trigger_ui.py
```

The UI runs at `http://127.0.0.1:17860` and sends backend-compatible `MusicDecisionRequest` payloads to `http://127.0.0.1:18080`.

## Settings Editor

A local GUI for `backend/.env` (Japanese by default; Chinese and English
selectable per browser session):

```powershell
uv run python tools/settings_ui.py            # or double-click settings_ui_start.bat
uv run python tools/settings_ui.py --env-file C:\path\to\copy.env   # try it on a copy
```

It runs at `http://127.0.0.1:17861` (loopback only). Saving validates with the
same `Settings` / `TensionBridgeSettings` classes the processes use, keeps
comments and ordering, backs the old file up to `backend/.env.bak/`, and never
writes `INTERVENTION_OBSERVE_TAKEOVER` (locked until the privacy review).
Changes take effect when the affected process restarts. Logic lives in
`app/infra/config_editor/`; field metadata is the `Ui(...)` marker on each
settings field, and UI text is in `app/infra/config_editor/locales/`.

For a deployment from scratch:

- With no `.env`, the form shows `.env.example`, and **Save** writes the whole
  commented example with the form's changes applied, not just the changed keys.
- An existing `.env` that predates newer settings lists the keys it lacks;
  ticking **Also write the keys missing from the file** adds them with the
  values already in effect, so the file becomes a complete record you can copy
  to another machine (secrets are added empty, to be filled in there).
- **Deployment check** (`app/infra/config_editor/preflight.py`) looks at what
  the file points to, using the form's unsaved values: PostgreSQL reachable and
  at the Alembic head, TAN_recommender and TAN_tension answering, the driver
  logged in to Spotify, `config/tension_driver_context.json` present and valid
  (send-ready when the bridge is not dry-run), `backend_start.bat` free of
  `--reload`/`--workers` while the loops are on, and the backend itself. Each
  failure comes with the command to fix it. It only reads; it starts, migrates
  and copies nothing.

## TAN_tension Bridge

The standalone bridge consumes the frozen TAN_tension v1 snapshot contract,
applies Realtime/freshness/quality gates, tracks `(session_id, sequence)`, and
can map confirmed high-pressure events into the existing
`POST /poc/music/decision` contract. It is intentionally separate from the
FastAPI lifecycle, so either external service can be restarted independently.

Create a local, ignored driver-context file:

```powershell
Copy-Item config/tension_driver_context.example.json config/tension_driver_context.json
```

The committed example is fail-closed: `fusion_to_stress` is empty and the
entry/exit thresholds are `null`. Dry-run still validates and observes
snapshots, but send mode refuses to start until the business-approved mapping
and thresholds have been added to the local file.

Fetch and inspect one snapshot without sending:

```powershell
uv run python tools/tension_bridge.py --once
```

Run continuous dry-run polling:

```powershell
uv run python tools/tension_bridge.py --dry-run
```

On Windows, `tension_bridge_start.bat` starts the same continuous dry-run mode.

After the mapping and trigger policy have been approved, start the backend and
explicitly enable sending:

```powershell
$env:TENSION_BRIDGE_ENABLED = "true"
uv run python tools/tension_bridge.py --send
```

`--send` is mandatory for network writes. Setting
`TENSION_BRIDGE_DRY_RUN=false` alone never enables them. The default decision
policy remains `recommend_only` with autoplay disabled.

Trigger behavior:

- the first snapshot and first snapshot of each new session are baselines;
- startup-high emission is disabled by default;
- entry requires the configured number of consecutive high samples;
- recovery uses the lower exit threshold, giving hysteresis;
- a cooldown limits entry/escalation attempts;
- a higher Fusion level can create one escalation event;
- stale, Analysis, waiting, degraded, stopped, invalid, duplicate, and
  out-of-order snapshots never emit.

The bridge creates deterministic IDs in the form
`ctx-tension-<session UUID without hyphens>-<sequence>`. A POST attempt,
including a timeout with an ambiguous result, consumes that trigger and is not
automatically retried. A later independent entry or escalation can still be
sent. This avoids accidental duplicate decisions.

Field provenance is explicit: only `current_state.stress.score` comes from the
configured TAN_tension Fusion mapping. Driver identity, preferences, driving
context, environment, emotion, fatigue, and heart rate are mimamori-side
configuration or documented fallbacks; the bridge does not claim they came
from TAN_tension.

Relevant environment variables are listed in `.env.example`. The local
context file is ignored by Git so real driver-specific values are not
committed.

## Fusion Coverage Probe (Phase 0)

`tools/fusion_coverage_probe.py` measures how often TAN_tension Fusion is
actually usable under real driving conditions. It is the blocking
pre-condition for the self-improving reranker design and is strictly
read-only: it polls `GET /api/v1/driver-state/latest`, records every snapshot,
and writes a report. It never sends a Decision and does not depend on
`TENSION_BRIDGE_ENABLED`.

```powershell
uv run python tools/fusion_coverage_probe.py --duration-min 30
```

On Windows, `fusion_coverage_probe_start.bat` runs the same 30-minute
recording. `Ctrl+C` stops early and still produces a report.

Outputs land in `backend/phase0_reports/` (Git-ignored, since the recordings
are subject-derived biometric traces):

- `<stem>.jsonl` -- one line per poll, replayable
- `<stem>.summary.json` -- machine-readable metrics
- `<stem>.md` -- human-readable report with a verdict

Thresholds can be re-explored against an existing recording without asking
anyone to drive again:

```powershell
uv run python tools/fusion_coverage_probe.py --analyze .\phase0_reports\<stem>.jsonl --min-coverage-ratio 0.4
```

The headline metric is `usable`, not `quality.fusion.valid`. The frozen
contract also returns a valid Fusion in `analysis` mode and `stopped` state, so
the raw flag can read high while nothing is consumable; `usable` additionally
requires `is_actionable()` to pass. See
`../docs/design/self-improving-reranker/phase0_fusion_coverage_runbook_jp.md`
(or the `_zh` version) for the full procedure and how to read the report.

## Playback Observation (Phase 1)

Measures whether a recommended track achieved its intended effect. After
playback starts, a background supervisor samples TAN_tension Fusion and the
Spotify player state, and on session end stores a measurement.

Disabled by default. When `PLAYBACK_OBSERVATION_ENABLED` is false the FastAPI
lifespan starts nothing and the endpoints report `enabled: false`, so behavior
is identical to before this feature existed.

```powershell
$env:PLAYBACK_OBSERVATION_ENABLED = "true"
uvicorn app.main:app --port 18080
```

Endpoints:

- `GET /poc/music/playback/observation/status` — supervisor state, counters, active session
- `POST /poc/music/playback/observation/start` — declare a system-initiated play
- `POST /poc/music/playback/observation/stop` — report an explicit skip or stop
- `GET /poc/music/playback/observation/recent` — recent outcomes plus the grade and unknown-reason distribution
- `GET /poc/music/playback/observation/{play_session_id}` — one session with its measurement

Tables created by `20260812_initial_schema`:

- `music_playback_session` — one row per playback of one track
- `music_playback_tension_sample` — the Fusion time series (~36 rows per track)
- `music_playback_outcome` — the derived measurement

### Forwarding to TAN_recommender (Phase 2)

Outcomes are delivered to `POST /v1/recommendations/effect-outcome`. Controlled
by its own switch, so Phase 1 can collect locally without a recommender:

```powershell
$env:OBSERVATION_FORWARD_ENABLED = "true"
```

Delivery is decoupled from measurement. Every outcome is written locally first
and delivery is a retry sweep over `forwarded_at IS NULL`, so a recommender that
is down, slow or restarting never costs a measurement. The remote endpoint is
idempotent on `play_session_id`, which makes retrying after an ambiguous timeout
safe; a `duplicate` response counts as delivered.

`forward_attempts` bounds the retries. The queue drains oldest-first, so a row
that can never be delivered — a measurement the contract rejects, say — would
otherwise block everything behind it. After `OBSERVATION_FORWARD_MAX_ATTEMPTS`
the row is given up on with its error recorded, and shows up as
`forward_backlog.exhausted` in the status endpoint rather than disappearing.

`discarded` outcomes are never forwarded: they carry no learning signal and
their driver id is by definition unusable.

Behavior worth knowing before changing this code:
- Session state lives in memory, so a single process is assumed. Multiple
  instances would double-sample. Sessions left `running` by a previous process
  are closed at startup.
- TAN_tension is polled here independently of `tools/tension_bridge.py`. Two
  five-second readers on a read-only endpoint is not a load concern.
- `POST /playback/execute` tells the supervisor when a play or switch came from
  the backend, so the outgoing track is recorded as `replaced` rather than being
  charged with a user skip.
- Grades are **provisional**. Final grading uses residualised gain, which needs
  cross-driver baseline statistics and belongs to TAN_recommender.
- `OBSERVATION_INCLUDE_UNRECOMMENDED` is false by default: playbacks that match
  no recommendation can never be scored, so no biometrics are stored for them.

Business parameters (`OBSERVATION_TARGET_LEVEL_*`, thresholds, validity floors)
are still awaiting sign-off — see section 16 of
`../docs/design/self-improving-reranker/self_improving_reranker_design_jp.md`.
Keep the switch off with real subjects until then.

## Database Migrations

This repository uses Alembic for backend-side persistence such as recommendation snapshots and feedback events.

```bash
alembic upgrade head
```

Or with `uv`:

```bash
uv run alembic upgrade head
```

The chain starts at `20260812_initial_schema`, which squashes the seven
migrations that preceded it. It assumes an empty database. A database still
carrying the old chain cannot be upgraded — drop the schema first, including
`alembic_version`, or Alembic will fail on a revision it can no longer find:

```bash
docker exec eos-postgres psql -U postgres -d eos_music -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
```
