# Delta Specification: roadmap-stage/phases

## ADDED Requirements

### Requirement: The Kilo stage engine records gateway spend

The Kilo stage engine SHALL record one spend ledger entry for each `step_finish` event of a Kilo run, with `provider="gateway"`, stage `stage`, request type `agent_run`, call path `kilo_cli`, the gateway route of the stage task as its model and the gateway host as its server. Each entry SHALL add to `devops_cli_ai_spend_usd_total` with `provider="gateway"` and the `row` of the request scope. The token counts of an entry SHALL come from `part.tokens` of the event, as its scenario gives them.

#### Scenario: A Kilo stage run records one spend entry per step_finish event

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k records_gateway_spend` runs a Kilo stage attempt whose child prints the captured output of `kilo` 7.8.40 in `tests/fixtures/kilo/run-json-7.8.40.jsonl`, with 2 `step_finish` events of 200 input, 800 cache read, 40 output and 5 reasoning tokens each
- **THEN** the prompt count of each event is `input` + `cache.read` + `cache.write` and its completion count is `output` + `reasoning`, because Kilo counts these apart, and the spend ledger holds 2 records with `provider="gateway"`, `stage="stage"`, `request_type="agent_run"`, `call_path="kilo_cli"`, 1000 prompt tokens, 800 cache read tokens, 45 completion tokens and 5 reasoning tokens, also when the child exits nonzero

#### Scenario: The Kilo stage spend reaches the spend counter

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k emits_spend_counter` runs a Kilo stage attempt inside the request scope of the stage row
- **THEN** a `devops_cli_ai_spend_usd_total` point carries `provider="gateway"` and `row="stage"`

### Requirement: A Kilo stage run has no subagents

The Kilo stage engine SHALL deny the `task` tool of Kilo, because a subagent sends model calls that print no `step_finish` event.

#### Scenario: The config of the run denies the task tool

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k writes_patch_summary` runs a Kilo stage attempt
- **THEN** `KILO_CONFIG_CONTENT` of the child holds `"permission": {"task": "deny"}`

### Requirement: A stopped Kilo run records the spend of its finished steps

A Kilo run that the stage deadline stops SHALL record one spend ledger entry for each `step_finish` event of the output that the child wrote before the stop, with the fields of the Kilo spend requirement. The run SHALL end as `timeout` with the counts of those events. A SIGTERM stop records no spend, because the process runner keeps no output on that path.

#### Scenario: A stopped Kilo run keeps the spend of the steps it finished

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k stopped_run` runs a Kilo stage attempt whose child prints one `step_finish` event and then reaches the stage deadline
- **THEN** the spend ledger holds the record of that event and the attempt ends as `timeout` with the request, tool call and token counts of that event
