# TAN Recommender

Standalone FastAPI recommender service for TAN.

> This project lives in the `recommender/` directory of the `prompt-generation-app`
> monorepo (formerly the `TAN_recommender` repository). In the docs of this project,
> "repo root" / "仓库根目录" / "リポジトリのルート" means this directory, and commands
> are run from here. The control service is in [`../mimamori/`](../mimamori/docs/README.md);
> see the [monorepo README](../README.md) for how the two fit together.

Current runtime behavior:

- keeps Spotify OAuth and `/v1/spotify/player-token`
- accepts upstream driving/context payloads and returns recommendation results
- uses embedding + Chroma retrieval for semantic recall
- enriches recommendation metadata from local PostgreSQL `music` schema first
- falls back to Spotify Web API only when local metadata is missing
- runs in read-only retrieval mode; ingest/build endpoints remain disabled

## Layout

```text
recommender/
  alembic/              # Alembic migrations
  docs/                 # current documentation (Japanese)
  scripts/              # local start and smoke scripts
  sql/                  # SQL helpers and legacy schema references
  src/tan_recommender/  # application code
  tests/                # smoke/unit/integration tests
```

## Setup

```powershell
Copy-Item .env.example .env
uv sync
```

Important environment variables:

- `DATABASE_URL`
- `CHROMA_HOST` / `CHROMA_PORT` / `CHROMA_COLLECTION`
- `CHROMA_NAMESPACE`
- `LLM_BASE_URL` / `LLM_MODEL` / `LLM_ENABLED`
- `EMBEDDING_BASE_URL` / `EMBEDDING_MODEL` / `EMBEDDING_DIMENSIONS`
- `AUDIO_RETRIEVAL_ENABLED` / `AUDIO_EMBEDDING_BASE_URL` / `AUDIO_COLLECTION`
- `FUSION_WEIGHT_LYRICS` / `FUSION_WEIGHT_AUDIO`
- `VECTOR_COLLECTION_STRICT_VALIDATION`
- `SPOTIFY_MARKET`

Notes:

- The service now loads the project-root `.env` automatically, so config does not depend on the current working directory.
- Chroma config is read from the same `.env` source used by application settings.
- Relative `CHROMA_PERSIST_PATH` values are resolved from the project root.
- `LLM_*` and `EMBEDDING_*` use an OpenAI-compatible API. Ollama is the default
  local example; the legacy `OPENAI_*` variables remain supported as fallback.

## Local Models With Ollama

Start the CPU-only Ollama container and pull the models selected in `.env`:

```powershell
docker compose -f .\docker-compose.llm.yml up -d
docker compose -f .\docker-compose.llm.yml exec ollama ollama pull qwen3:4b-instruct
docker compose -f .\docker-compose.llm.yml exec ollama ollama pull qwen3-embedding:4b
```

Changing the embedding model requires a new model-specific Chroma collection.
After PostgreSQL contains lyrics chunks and Chroma is running, build it with:

```powershell
uv run python .\scripts\rebuild_vector_index.py
```

The command refuses to write into a non-empty collection unless `--resume` is
passed. Keep the previous collection until the new one passes smoke tests so a
rollback only requires restoring the old model and `CHROMA_COLLECTION` config.
See [local development](docs/operations/local-development.ja.md).

## Optional Audio-Vector Retrieval

M5 can query the lyric collection and the CLAP `audio_v1` collection in the
same recommendation request. The two similarities are joined by Spotify track
ID and combined with configurable weights. If either branch is unavailable,
the surviving branch automatically receives full weight.

The validated OpenAI setup keeps both collections in the Chroma instance
managed by `tool/audio_vdb_builder/docker-compose.chroma-cosine.yml` at
`127.0.0.1:8001`: `music_lyrics_openai_v1_lyrics_v1_cosine` contains 101 lyric
vectors and `audio_v1` contains 84 CLAP vectors. `.env.openai.example` points at
lyric_vdb_builder's lyrics-only instance on `8000` (as in the deployment guide); for
hybrid retrieval set `CHROMA_PORT=8001` in it and in `tool/lyric_vdb_builder/.env`.

Start the OpenAI-compatible CLAP endpoint from this repo (or run
`clap_start.bat`). It reads the project `.env`, reuses `AUDIO_EMBEDDING_MODEL`
and `AUDIO_EMBEDDING_DIMENSIONS`, and listens on `CLAP_SERVICE_HOST` /
`CLAP_SERVICE_PORT` (default `127.0.0.1:8091`). The first request loads the
model, which takes about 60 seconds:

```powershell
uv sync --extra clap
uv run --extra clap python .\scripts\serve_clap_embeddings.py
```

`audio_v1` itself is built by [`tool/audio_vdb_builder`](tool/audio_vdb_builder/readme.md),
the former standalone `TAN_audio_VDBBuilder` repository, now an independent uv
project in this repo (its own `pyproject.toml`, `.venv` and `.env`). It maps local
audio clips to tracks of the main database, encodes them with CLAP and writes the
collection; see its [tutorial](tool/audio_vdb_builder/docs/tutorial.md) and
section 11 of the [deployment guide](docs/operations/deployment.ja.md). The builder
does not serve queries: the endpoint above is the only CLAP service.

Then copy the `AUDIO_*` and `FUSION_WEIGHT_*` values from the appropriate env
example and set `AUDIO_RETRIEVAL_ENABLED=true`. The two fusion weights must sum
to `1.0`. The default remains disabled, so existing lyric-only deployments are
unchanged.

## Database And Migrations

This repo now uses Alembic for DB migrations.

Run:

```powershell
uv run alembic upgrade head
```

The chain was squashed on 2026-08-12 into a single declarative baseline:

- `20260812_0001` — creates all seven `public.music_*` tables this service owns

It records its revision in `public.alembic_version_recommender`, not the default
`alembic_version`: the same database also carries the `tool/lyric_vdb_builder/backend/db/postgres`
chain. That chain is independently squashed to `20260824_0001`, owns only the
`music` schema, and keeps using `public.alembic_version`.

Because the baseline is declarative it only runs against a database that does
not already have these tables. An existing database is re-stamped instead:

```powershell
uv run alembic stamp 20260812_0001
Get-Content .\sql\drop_deprecated_tables.sql | docker exec -i MainDB_postgres16 psql -p 5431 -U music_app -d music_reco
```

The second command removes `music_item_similarity`,
`music_recommendation_model_run` and `music_user_tag_profile`, all left over
from superseded specifications. See [deployment.md](docs/operations/deployment.ja.md)
for the full procedure.

If your database was initialized from
`tool/lyric_vdb_builder/backend/db/postgres/init/001_schema.sql`, note:

- main music metadata tables live under schema `music`
- `music_spotify_token` is not created by that upstream schema
- this repo adds `public.music_spotify_token` via Alembic

There is also a direct SQL fallback if needed. Note that `psql` cannot parse
`DATABASE_URL` (it carries SQLAlchemy's `+asyncpg` driver suffix), and a fresh
machine has no `psql` on PATH, so go through the container:

```powershell
Get-Content .\sql\add_music_spotify_token_public.sql | docker exec -i MainDB_postgres16 psql -p 5431 -U music_app -d music_reco
```

## Start

```powershell
uv run uvicorn tan_recommender.app.main:app --host 127.0.0.1 --port 18090 --reload
```

Or:

```powershell
.\recommender_start.bat
```

Health check:

```powershell
Invoke-RestMethod http://127.0.0.1:18090/healthz
```

## Recommendation Metadata Enrichment

When Chroma retrieval returns only `spotify_track_id` and lyrics chunks, the service now fills `title`, `artist`, `album`, `image_url`, and `external_url` in this order:

1. local PostgreSQL main music tables:
   - `music.tracks`
   - `music.songs`
   - `music.albums`
2. Spotify Web API fallback

This keeps `/decide` fast and avoids depending on online lookups when the local main DB already has track metadata.

## OAuth Token Storage

Spotify OAuth token handling works like this:

- preferred path: save/load from `public.music_spotify_token`
- fallback path: keep token in in-memory process storage when DB persistence fails

In-memory fallback is temporary:

- survives only within the current FastAPI process
- is lost on restart or reload
- does not sync across multiple instances

After creating `public.music_spotify_token`, re-authorize once to persist the token in DB.

## Effect Outcome Ingest (Self-Improving Reranker, Phase 2)

`POST /v1/recommendations/effect-outcome` receives one observed playback outcome
from TAN_mimamori: whether a recommended track actually moved the driver toward
the intended state. Rows land in `music_track_effect_event`.

Phase 2 is an observation period. Nothing here feeds ranking yet — the reranker
starts consuming these rows in Phase 4, after Phase 3 adds residualisation and
aggregation.

Design: [`../mimamori/docs/design/self-improving-reranker/`](../mimamori/docs/design/self-improving-reranker/).

Behavior that matters:

- **Idempotent on `play_session_id`** (`event_key = outcome:<id>`). The sender
  retries after an ambiguous timeout, so re-delivery must not duplicate. A
  conflict updates the row and the response reports `duplicate`.
- **A storage failure returns 503, never a success.** The sender decides whether
  to retry from the status code; silently dropping a measurement is worse than
  an error.
- **`baseline_band` is derived here** from `baseline_mean` rather than accepted
  from the caller, so the residualisation grouping key stays consistent with the
  aggregation that consumes it. The raw mean is kept alongside it.
- **`provisional_grade`, not `grade`.** Terminal for the skip, unknown and
  discarded cases; the physiological grades are recomputed from residualised gain
  in Phase 3.
- **Deliberately not `music_user_track_event`.** That table's weights use a
  LIKE=4.0 / DISLIKE=-3.0 / SKIP=-1.0 scale, incompatible with the -2..+1 effect
  scale, and mixing them would contaminate the existing reranker's track and
  artist signals.

`GET /v1/debug/effect-outcomes` lists recent rows, the grade and unknown-reason
distribution, and `baseline_band_stats` — the mean and spread of `oriented_gain`
per `(target_effect, baseline_band)`. That last one is the statistic Phase 3's
residualisation will subtract, surfaced early so the regression-to-the-mean bias
can be measured before anything depends on it.

## Effect Score Aggregation (Phase 3)

Turns a window of stored outcomes into one score per candidate track.
Computed and exposed for inspection only — ranking is unaffected until Phase 4,
so nothing here is on the `/decide` path.

Pipeline, in `application/recommendation_v2/effect_scoring.py`:

1. **Residualise** against the mean gain of other playbacks that started from the
   same Fusion band. Recommendations fire at stress peaks, so the driver settles
   regardless of what plays; without this the ranking learns "was played at a
   peak" rather than "works".
2. **Grade and score** from the residual, not the raw gain, so the grades
   themselves are debiased. `provisional_grade` from TAN_mimamori is advisory: a
   row labelled `bad` with a strongly positive gain scores as good.
3. **Decay** exponentially by age, with the window as a hard ceiling.
4. **Shrink** means toward zero, so one bad playback is not fatal.
5. **Fall back** track → artist → genre. Track evidence is far too sparse alone.
6. **Add a UCB bonus**, largest where evidence is thinnest, so a badly scored
   track can be reconsidered and unheard tracks stay reachable.

All arithmetic is in Python rather than SQL. At PoC volume that costs nothing and
buys testability, re-parameterisation, and a trace that can be checked by hand.
If the event count outgrows one process, steps 1 and 3 are what to push into SQL.

`GET /v1/debug/effect-scores?track_ids=...&driver_id=...` returns each score with
its per-layer evidence, the parameters in effect, the grade distribution, how much
residualisation moved, and the baseline band statistics it subtracted.

### Offline replay

Re-grade stored history under different parameters without collecting new data —
the reason the raw outcome rows are kept. Read-only.

```powershell
uv run python .\scripts\effect_score_replay.py
uv run python .\scripts\effect_score_replay.py --grade-threshold 0.25
uv run python .\scripts\effect_score_replay.py --residualize-min-n 5 --json
```

Passing any override prints the current configuration and the candidate side by
side, plus what moved between them. Grading is deliberately independent of the
window, so the distributions stay comparable across runs.

## Effect Reranking (Phase 4)

The first stage that actually changes recommendations. Default off.

```powershell
$env:RECOMMENDER_EFFECT_RERANK_ENABLED = "true"
```

`PersonalizationReranker` blends five terms:

```text
raw = w_sem     * semantic
    + w_track   * tanh(track_affinity / scale)
    + w_artist  * tanh(artist_affinity / scale)
    + w_effect  * tanh(effect_mean / effect_scale)   # Phase 4
    + w_explore * ucb_bonus                          # Phase 4
```

Ordering uses the unclamped `raw`; the reported `score` is a logistic map of it,
kept in `score_detail` alongside `rerank_raw`. `_clamp01` used to be applied to
the blend itself, which collapsed every candidate above 1.0 onto the same score
and left the ordering to chance. A min-max normalisation would have fixed the
ordering but pinned the top candidate at 1.0, which in turn pins the confidence
the orchestrator derives from it; the logistic is monotone and independent of the
rest of the candidate set.

The personalisation and effect gates are independent. Missing accept/skip history
no longer blocks effect reranking, and vice versa. `reason` reports which ran:
`personalized`, `personalized_with_effect`, `effect_only`, or `effect_disabled`.

If effect scores cannot be loaded the request degrades to personalisation only
rather than failing.

### A/B split

```powershell
$env:RECOMMENDER_EFFECT_AB_ENABLED = "true"
$env:RECOMMENDER_EFFECT_AB_TREATMENT_RATIO = "0.5"
```

Bucketing is deterministic on `context_id` (falling back to `driver_id`), not
random: a retried `/decide` must land in the same arm, and the assignment has to
be reproducible. The arm is recorded on every decide as the
`reranker.effect_arm` trace entry — including while the flag is off — so the two
groups can be compared from stored snapshots.

### Weight magnitudes

At `RECOMMENDER_EFFECT_WEIGHT=0.35` a saturated effect term contributes about
0.27 (`tanh` bound times the weight). That can flip a semantic gap of ~0.25 but
not one of 0.4, so with the current defaults the effect term is a correction
rather than the dominant signal. These are the design document's starting values,
not tuned ones — tuning requires observed outcomes that do not exist yet.

## Smoke Test

Strict smoke test:

```powershell
uv run python .\scripts\contract_smoke_strict.py --base-url http://127.0.0.1:18090 --driver-id driver_001
```

Minimum smoke test:

```powershell
uv run python .\scripts\contract_smoke.py --base-url http://127.0.0.1:18090 --driver-id driver_001
```

Recommended manual checks:

1. `GET /healthz`
2. `GET /v1/spotify/login`
3. `GET /v1/spotify/status`
4. `POST /v1/recommendations/decide`
5. `POST /v1/recommendations/feedback`

## Key Files

- `src/tan_recommender/app/main.py`
- `src/tan_recommender/application/spotify_oauth.py`
- `src/tan_recommender/application/recommendation_v2/orchestrator.py`
- `src/tan_recommender/application/recommendation_v2/profile.py`
- `src/tan_recommender/application/recommendation_v2/retrieval.py`
- `src/tan_recommender/infrastructure/vector_store/chroma_store.py`
- `src/tan_recommender/infrastructure/repositories/main_music_catalog_repository.py`
- `src/tan_recommender/infrastructure/repositories/spotify_token_repository.py`

## Related Docs

- [Documentation index](docs/README.md)
- [Service overview](docs/architecture/service-overview.ja.md)
- [Recommendation flow](docs/architecture/recommendation-flow.ja.md)
- [API guide](docs/product/api-guide.ja.md)
- [Local development](docs/operations/local-development.ja.md)
- [Deployment guide](docs/operations/deployment.ja.md)
- [Software specification](docs/specifications/software-specification.ja.md)
