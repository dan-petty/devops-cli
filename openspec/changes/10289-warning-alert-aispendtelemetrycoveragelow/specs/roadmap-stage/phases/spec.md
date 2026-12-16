# Delta Specification: roadmap-stage/phases

## ADDED Requirements

### Requirement: The Kilo stage engine records gateway spend

The Kilo stage engine SHALL record one spend ledger entry for each `step_finish` event of a Kilo run, with `provider="gateway"`, stage `stage`, request type `agent_run`, call path `kilo_cli`, the gateway route of the stage task as its model, the gateway host as its server, and the `input` and `output` tokens of the event. Each entry SHALL add to `devops_cli_ai_spend_usd_total` with `provider="gateway"` and the `row` of the request scope.

#### Scenario: A Kilo stage run records one spend entry per step_finish event

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k records_gateway_spend` runs a Kilo stage attempt whose child prints the Kilo line `{"type":"step_finish","part":{"type":"step-finish","tokens":{"input":120,"output":45,"reasoning":0,"cache":{"read":0,"write":0}}}}` (120 input tokens, 45 output tokens) and exits 0
- **THEN** the spend ledger holds one record with `provider="gateway"`, `stage="stage"`, `request_type="agent_run"`, `call_path="kilo_cli"`, 120 prompt tokens and 45 completion tokens

#### Scenario: The tokens of a real Kilo event come from part.tokens

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k event_tokens` reads the Kilo line `{"type":"step_finish","part":{"type":"step-finish","tokens":{"input":120,"output":45,"reasoning":0,"cache":{"read":0,"write":0}}}}`, and a line with a top-level `tokens` field only
- **THEN** the first read returns 120 input and 45 output tokens from `part.tokens`, and the second read returns its top-level counts as a fallback

#### Scenario: The Kilo stage spend reaches the spend counter

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k emits_spend_counter` runs a Kilo stage attempt inside the request scope of the stage row
- **THEN** a `devops_cli_ai_spend_usd_total` point carries `provider="gateway"` and `row="stage"`

### Requirement: A stopped Kilo run records the spend of its finished steps

A Kilo run that the stage deadline stops SHALL record one spend ledger entry for each `step_finish` event of the output that the child wrote before the stop, with the fields of the Kilo spend requirement. The run SHALL end as `timeout` with no counts.

#### Scenario: A stopped Kilo run keeps the spend of the steps it finished

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k stopped_run` runs a Kilo stage attempt whose child prints one `step_finish` event and then reaches the stage deadline
- **THEN** the spend ledger holds the record of that event and the attempt ends as `timeout` with no counts
