# Music PoC API Contracts

Reviewed 2026-09-27 against `c133abb`. These stable-path JSON Schema fixtures and examples are consumed by `test/test_contract_schemas.py`; the frozen tension v1 contract is consumed by `test/test_tension_contract.py`.

The static `music_poc_openapi.yaml` is the original **three-POST-endpoint subset**, not a complete export of FastAPI. Player, playback observation and intervention routes are implemented but absent from that file. Use runtime `/openapi.json` and the [current API inventory](../specifications/current_implementation_jp.md) for the full surface. Runtime validation/response behavior is defined by `backend/app/api/`, `backend/app/schemas/` and `backend/app/api/errors.py`; the static file includes historical proposed error responses and is not proof that every listed status is emitted.

`music_llm_tool_call.schema.json` and `music_policy_constraints.schema.json` retain the original PoC contract vocabulary; their presence does not imply a local LLM tool executor. Recommendation implementation lives in TAN_recommender. Its separate consumer models are in [recommender_service_models.py](../../backend/app/schemas/recommender_service_models.py), including Phase C intervention context and effect-outcome delivery.

Frozen sensor contract: [tension/v1](tension/v1/README.md). Change schemas, examples, Pydantic models and tests together when intentionally changing a contract; do not move these fixtures during document cleanup.

## Files

- `music_decision_request.schema.json`
- `music_decision_response.schema.json`
- `music_playback_execute_request.schema.json`
- `music_playback_execute_response.schema.json`
- `music_observation_ingest_request.schema.json`
- `music_observation_ingest_response.schema.json`
- `music_error_response.schema.json`
- `music_llm_tool_call.schema.json`
- `music_policy_constraints.schema.json`
- `music_poc_openapi.yaml`

## Intended API Mapping

- `POST /poc/music/decision`
  - request: `music_decision_request.schema.json`
  - response: `music_decision_response.schema.json`
- `GET /poc/music/decision/latest` (optional `context_id`)
  - response: `music_decision_response.schema.json` (the stored decision, read-only)
- `POST /poc/music/playback/execute`
  - request: `music_playback_execute_request.schema.json`
  - response: `music_playback_execute_response.schema.json`
- `POST /poc/music/observation/ingest`
  - request: `music_observation_ingest_request.schema.json`
  - response: `music_observation_ingest_response.schema.json`

## Validation Notes

- Strict mode is enabled (`additionalProperties: false`) in core objects.
- `intent` is fixed to `music_mood_regulation`.
- `event_type` and key enums are constrained for PoC stability.
- `playback_action` is decision output only; execution should happen in a separate endpoint.

## Scope of validation

Passing fixture tests establishes the tested schema/model cases, not complete parity between the static OpenAPI and all runtime routes. The two historical suggested files (`music_observation_event.schema.json`, `music_metrics_snapshot.schema.json`) have not been delivered and are not runtime dependencies.

## Examples

- `examples/music_decision_request.valid.json`
- `examples/music_decision_request.invalid.json`
- `examples/music_decision_response.valid.json`
- `examples/music_playback_execute_request.valid.json`
- `examples/music_playback_execute_response.valid.json`
- `examples/music_observation_ingest_request.valid.json`
- `examples/music_observation_ingest_response.valid.json`
- `examples/music_error_response.valid.json`
