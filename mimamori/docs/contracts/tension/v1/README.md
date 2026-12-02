# TAN_tension Driver State Contract v1

This directory vendors the frozen TAN_tension v1 consumer contract so that
TAN_mimamori validation and CI do not depend on a sibling repository checkout.

Upstream source:

- `TAN_tension/docs/tension_api_contract_v1.md`
- `TAN_tension/docs/contracts/tension_driver_state_v1.schema.json`
- `TAN_tension/docs/contracts/examples/tension_driver_state_v1.*.json`

The files were synchronized on 2026-07-25. Any upstream contract change must
update the schema, all examples, Pydantic models, and contract tests together.
