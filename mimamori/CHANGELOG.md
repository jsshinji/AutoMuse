# Changelog

Notable changes to `TAN_mimamori`.

This file starts on 2026-08-03. For earlier history, see `git log`.
Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Repository

- **Moved into the `prompt-generation-app` monorepo as `mimamori/`** (snapshot of
  `TAN_mimamori@4219f01`, 2026-11-13; history stays in the old repository). Nothing in
  the code depends on the location. The recommender service is now the sibling
  directory `../recommender/`.
- **The monorepo is renamed `AutoMuse`** (formerly `prompt-generation-app`, 2026-12-08;
  remote `github.com/jsshinji/AutoMuse`). Docs and example paths use the new name.

### Changed

- **Retired seven settings that nothing read**: `APP_ENV`, `REDIS_URL`, `LLM_BASE_URL`,
  `RECOMMENDER_STORE_MODE`, and the Spotify OAuth client settings
  `SPOTIFY_ACCOUNTS_BASE_URL`, `SPOTIFY_CLIENT_ID`, `SPOTIFY_CLIENT_SECRET` (OAuth runs in
  TAN_recommender, which reads its own copies). They are gone from `Settings` and
  `.env.example` and listed in `RETIRED_KEYS`, so the settings editor reports a
  leftover line as safe to delete instead of as missing or unknown. No behaviour
  changes; existing `.env` files keep working.

- **Squashed the migration chain into a single initial migration.** The seven
  migrations from `20260511` to `20260803_02` are replaced by
  `20260812_initial_schema`. Every deployed database is rebuilt from empty at
  this point, so no device carries history that needs replaying.

  The squash also drops what the chain was still carrying but the application
  never used, per `docs/archive/reports/db_audit_summary_20260812_zh.md`:

  - `music_user_tag_profile` — from the abandoned local preference-profile
    design. Nothing has ever read or written it.
  - `music_spotify_token` — Spotify OAuth moved to TAN_recommender and the local
    store is `InMemorySpotifyTokenStore`, so the table was dead on arrival.
  - The five Route A collaborative-filtering tables were created by `20260516`
    and dropped again by `20260608`; they cancel out and no longer appear.
  - `backend/app/infra/sql/20260511_recommendation_min.sql`, an unreferenced
    second copy of the schema that could only drift.

  Verified by expanding the old chain and the new migration with
  `alembic upgrade head --sql` and diffing table by table: the only differences
  are the two removed tables and their index. **Upgrading an existing database
  is not supported** — drop the schema, including `alembic_version`, and run
  `alembic upgrade head` against an empty database.

### Added

- **`GET /poc/music/decision/latest` (optional `context_id`)** returns the
  stored `MusicDecisionResponse` as a whole — reason, music strategy and trace
  included — read-only. The UI module's explainer screen uses it to show why
  the tracks were picked; `/player/latest-recommendations` only carries the
  target effect and the track list. Both endpoints now share one lookup,
  `latest_decision.find_decision_response()` (database snapshot first, the
  in-memory copy as fallback). Interface A-1 in `../UI/docs/02-architecture.md`.

- **Settings editor for `backend/.env` (P1).** `tools/settings_ui.py` /
  `settings_ui_start.bat` serve a local Gradio form at
  `http://127.0.0.1:17861`, grouped by feature, with the five run-mode presets
  of the intervention operation guide. Saves are validated by constructing the
  real `Settings` and `TensionBridgeSettings` (so what the editor accepts, the
  processes start with), plus warnings for combinations that start but do not
  run. The file is rewritten line by line — comments, ordering and unknown keys
  survive — after a diff preview, with a backup and an audit line under
  `backend/.env.bak/`. Secrets are never echoed back; high-risk switches need
  explicit confirmation; `INTERVENTION_OBSERVE_TAKEOVER` is read-only until the
  privacy review. UI text is Japanese by default, with Chinese and English per
  browser session. Field metadata is a new `Ui(...)` marker on each settings
  field (`app/infra/settings_meta.py`), and drift tests fail when a field lacks
  metadata or any language's text. Design:
  `docs/design/settings-ui/settings-ui-design_zh.md`.

- **Settings editor: deployment from scratch.** The editor used to write only
  the keys that changed, so a save on a fresh machine (no `.env`) produced a
  file holding a handful of keys, and an `.env` older than the newest settings
  stayed incomplete forever. Now a missing `.env` is edited on top of
  `.env.example` and the first save writes the complete commented example plus
  the form's changes. An existing file lists the keys it lacks, and **Also
  write the keys missing from the file** adds them with the values already in
  effect (secrets empty), so behaviour is unchanged but the file can be carried
  to another machine. A new **deployment check**
  (`app/infra/config_editor/preflight.py`) covers what `.env` only points to:
  PostgreSQL reachable and at the Alembic head, TAN_recommender and TAN_tension
  answering, the driver's Spotify login, `config/tension_driver_context.json`
  present and valid (send-ready when the bridge is not dry-run), a launcher
  without `--reload` while the loops run, and the backend process. It checks
  the form's unsaved values, only reads, and gives the fix command for each
  failure.

- **Phase 2 of the self-improving reranker: the delivery path.** Observed
  outcomes are forwarded to TAN_recommender's new
  `POST /v1/recommendations/effect-outcome`. Still an observation period: nothing
  on either side feeds ranking yet.

  Controlled by its own `OBSERVATION_FORWARD_ENABLED` switch, default off, so
  Phase 1 can keep collecting locally without a recommender in the loop.

  - `RecommendationEffectOutcomeRequest` / `Response` in
    `app/schemas/recommender_service_models.py`, duplicated verbatim in
    TAN_recommender's copy of that module. The two must change together.
  - `app/services/playback_observation/forwarder.py` builds the request from a
    pending outcome row and drains the queue.
  - Delivery is decoupled from measurement: outcomes are written locally first
    and delivery is a retry sweep over `forwarded_at IS NULL`, so a recommender
    that is down, slow or restarting never costs a measurement. The remote
    endpoint is idempotent on `play_session_id`, which is what makes retrying
    after an ambiguous timeout safe; a `duplicate` response counts as delivered.
  - Migration `20260803_02_playback_outcome_forwarding` adds `forward_attempts`,
    `forward_error` and `forward_last_attempt_at`. The queue drains oldest-first,
    so a row that can never be delivered would otherwise block everything behind
    it forever; attempts are now bounded and the row is given up on with its
    error recorded rather than silently stuck.
  - `GET /playback/observation/status` reports `forward_backlog` split into
    `pending` and `exhausted`, so given-up rows stay visible.
  - `discarded` outcomes are never forwarded — no learning signal, and their
    driver id is by definition unusable.
  - 17 forwarder tests plus supervisor-level integration coverage.

- **Phase 1 of the self-improving reranker: playback observation.** A background
  supervisor (`app/services/playback_observation/`) samples TAN_tension Fusion
  and the Spotify player state during playback and, when a session ends, derives
  and stores a measurement. Read-only with respect to recommendations: it never
  contacts TAN_recommender, and forwarding is left to Phase 2 with outcomes
  waiting at `forwarded_at IS NULL`.

  Disabled by default. With `PLAYBACK_OBSERVATION_ENABLED` false the lifespan
  starts nothing and the endpoints report `enabled: false`, so behavior is
  identical to before.

  - Migration `20260803_playback_observation` adds `music_playback_session`,
    `music_playback_tension_sample` (the replayable Fusion time series, ~36 rows
    per track) and `music_playback_outcome`.
  - `scoring.py` implements the grade rules as pure functions, including the
    target-band definition of improvement and the `unknown` grade for
    insufficient or non-user-driven observations.
  - `session_state.py` infers session boundaries and `end_reason` from player
    observations. Spotify's API does not say *why* playback stopped, so a real
    skip has to be separated from a pause, a Bluetooth drop and a
    system-initiated switch — grading a non-user interruption as an early skip
    would penalise a track for something the driver never did.
  - `SpotifyClient.get_player_state()` reads `GET /me/player`. Unlike the other
    methods on that client it has no mock fallback: fabricating player state
    would fabricate measurements, so a missing token yields `reachable=false`.
  - Endpoints under `/poc/music/playback/observation/` expose supervisor status,
    a system-initiated-play marker, an explicit stop signal, per-session detail,
    and the recent grade plus unknown-reason distribution that the Phase 1
    acceptance criteria are read from.
  - `POST /playback/execute` now marks backend-initiated plays so the outgoing
    track is recorded as `replaced` instead of being charged with a user skip.
  - 114 tests across scoring branches, state-machine transitions, the supervisor
    loop, and the API.

  Two deliberate deviations from the design document, both noted in code and in
  the document itself:

  - Playbacks matching no recommendation are not observed by default
    (`OBSERVATION_INCLUDE_UNRECOMMENDED=false`). They can never be scored, so
    storing biometric traces for them would be collection without purpose.
  - Client stop reports are restricted to `user_skip` and `stopped`. A client may
    not declare `completed` or a grade; those are inferred from observation only.

- **Self-improving reranker design** (`docs/design/self-improving-reranker/`).
  Design for scoring recommended tracks by their measured effect on the driver:
  after playback starts, TAN_tension Fusion is sampled continuously and the
  track is graded good / neutral / bad / early-skip, feeding a historical
  scoring window that the recommender uses to rerank. Chinese and Japanese
  versions are equivalent and cover the responsibility split between mimamori
  (measurement) and TAN_recommender (learning), the data model, the aggregation
  and ranking algorithm, the observation service, configuration, rollout phases,
  acceptance criteria, known limits, and open business parameters.
  Status is Draft: Phase 1 is blocked until the six items in section 16 are
  confirmed. No production code paths are affected by this document.

  Notable design decisions recorded there:

  - "Improvement" is defined as movement toward a target Fusion band
    (`|baseline - target| - |effect - target|`) rather than a plain difference,
    because `refresh_up` is not a monotonic direction.
  - A fifth grade, `unknown`, is added for insufficient or non-user-driven
    observations. Those are never counted as `neutral`.
  - Grades are computed from *residualised* gain (relative to other playbacks
    starting from the same Fusion band) to cancel the regression-to-the-mean
    bias introduced by triggering recommendations at stress peaks.
  - Scores aggregate over track, artist, and genre/tag layers with a global
    prior blended into per-driver signal, using exponential decay plus a
    shrinkage mean rather than a raw sum.
  - A UCB uncertainty bonus is included so that negatively scored tracks are not
    permanently suppressed and unheard tracks can still surface.

- **Phase 0 Fusion coverage probe** (`backend/tools/fusion_coverage_probe.py`).
  Strictly read-only tool that answers the design's blocking pre-condition: is
  Fusion usable often enough, under real driving posture, for a playback to be
  scorable? It polls `GET /api/v1/driver-state/latest`, records every snapshot
  to JSONL, and emits a Markdown report plus a machine-readable summary with a
  `GO` / `MARGINAL` / `NO_GO` / `INVALID_RUN` / `INCONCLUSIVE` verdict.
  It never sends a Decision and does not depend on `TENSION_BRIDGE_ENABLED`.

  Beyond raw coverage the report provides:

  - **Simulated playback feasibility** -- a playback window is slid across the
    trace and scored against the Phase 1 rules, so the headline number reflects
    how many playbacks would actually be scorable rather than how many
    individual samples were valid. Evenly scattered dropout and one continuous
    blackout across the effect window give the same raw coverage but very
    different feasibility.
  - **AU near-miss rate** -- the share of rejected AU samples whose confidence
    fell in 0.6-0.8. A high value means the contract's 0.8 bar is the
    bottleneck, not camera placement.
  - **Threshold calibration data** -- the distribution of
    `effect_mean - baseline_mean` over simulated windows. Recording happens
    without music, so this is the natural drift that residualisation is meant to
    subtract, and it gives empirical grounding for the +/-0.5 grade threshold.
  - **Offline re-analysis** (`--analyze`) -- recorded JSONL can be re-scored
    under different parameters without anyone driving again.

- **Phase 0 runbook** (`phase0_fusion_coverage_runbook_zh.md` / `_jp.md`).
  Pre-conditions, commands, how to read each report section, verdict handling,
  troubleshooting, and subject-data handling. Recommends at least two
  recordings (day/night affects AU, urban/highway affects RRI).

- `backend/fusion_coverage_probe_start.bat` for a double-click 30-minute
  recording on Windows, matching the existing `tension_bridge_start.bat` style.

- `test/test_fusion_coverage_probe.py` -- 45 tests covering sample construction
  and usability, summary statistics, playback-window simulation, verdict
  selection, recording round-trip, and the CLI.

### Fixed

- **`music_decision_response.schema.json` rejected real decision responses.**
  The contract had drifted from `MusicDecisionResponse`, so actual
  `POST /poc/music/decision` and `GET /poc/music/decision/latest` bodies failed
  it. Every recommendation object is closed (`additionalProperties: false`) but
  lacked the optional `album`, `image_url` and `external_url`, so any response
  with a cover image was invalid. Fields the model types as `X | None` were
  typed as non-nullable, although FastAPI serialises them as `null`:
  `playback_action.device_id` (null in every response today),
  `playback_action.track_id` (null when there are no candidates), `trace` and
  `trace.tool_calls[].latency_ms`. All of these are now `string`/`integer`/`object`
  or `null`. The Pydantic models and API behaviour are unchanged; the valid example
  now carries the cover fields. `test/test_contract_schemas.py` used to validate
  only the hand-written example; it now also validates real
  `model_dump(mode="json")` output (every optional filled, optionals left unset,
  `trace` null), so the next drift fails a test. Run it with the `dev` extra —
  without `jsonschema` the schema tests are skipped, not failed.

- **`prev_track_id` could point at a session's own track.** The session tracker
  recorded the currently playing track as "last seen" before deciding whether to
  open a session, so the first observed playback got itself as its predecessor
  and was labelled `switch` instead of `autoplay`. The carry-over control
  variable was therefore useless exactly where it mattered. Last-seen is now
  updated after the start decision, and never attributed when it equals the
  starting track.

- **Phase 0 gate corrected to require actionability, not just
  `quality.fusion.valid`.** The frozen TAN_tension v1 contract also returns
  `fusion.valid = true` with a real level in `analysis` mode and in `stopped`
  state (verifiable against `docs/contracts/tension/v1/examples/`). The original
  design placed its 50% gate on the raw flag, so a recording taken before anyone
  pressed Start would have reported perfect coverage with zero consumable data.

  The probe's primary metric is now
  `usable = quality.fusion.valid AND is_actionable(snapshot)`, reusing the
  existing gate in `app/services/tension_bridge_policy.py`. Dropout-run,
  level-distribution, and window-simulation statistics all use the same
  predicate. When raw validity exceeds usability by more than 20 points the
  probe returns `INVALID_RUN` and points at the recording procedure instead of
  blaming the sensor. Both design documents, their Phase 0 sections, and their
  acceptance criteria were updated to match.

- The probe silences per-poll `httpx` INFO logging, which would otherwise emit
  360 lines over a 30-minute run and bury the progress output.

- `read_recording` reports the offending file and line number for a truncated
  or malformed sample instead of surfacing a raw `KeyError`, which matters for
  recordings cut short by a crash mid-write.

### Changed

- `backend/README.md` documents the coverage probe alongside the TAN_tension
  bridge.
- `docs/README.md` indexes the new design directory.
- `.gitignore` excludes `backend/phase0_reports/`. Recordings are
  subject-derived biometric traces and belong under the study's data policy,
  not in Git.
