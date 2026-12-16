## ADDED Requirements

### Requirement: The Kilo stage engine keeps the full model name

The Kilo stage engine SHALL remove from the resolved stage model name only a prefix that names a provider. A model tag SHALL stay part of the name.

#### Scenario: A tagged model with no provider prefix

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k keeps_a_model_tag` resolves the stage endpoint with provider `ollama` and model `qwen3.8:27b`
- **THEN** the model is `qwen3.8:27b` and the base URL is none

#### Scenario: A gateway model keeps its tag

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k removes_the_provider_prefix` resolves the stage endpoint with provider `gateway` and model `qwen3.8:27b`
- **THEN** the model is `qwen3.8:27b` with no `openai-chat:` prefix, and the base URL is the gateway URL

### Requirement: The Kilo stage engine starts no run without a gateway URL

The Kilo stage engine SHALL end a run as `setup`, and start no `kilo` child, when the stage endpoint has no base URL.

#### Scenario: No base URL resolves

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k no_gateway_url` runs the engine with a provider that gives no base URL
- **THEN** the run ends as `setup`, no child starts, and the stop line names `ConfigurationError`

## MODIFIED Requirements

### Requirement: A stopped Kilo run records the spend of its finished steps

A Kilo run that the stage deadline or a SIGTERM stops SHALL record one spend ledger entry for each `step_finish` event of the output that the child wrote before the stop, with the fields of the Kilo spend requirement. A run that the deadline stops SHALL end as `timeout` with the counts of those events. A run that a SIGTERM stops SHALL raise the kill again.

#### Scenario: A stopped Kilo run keeps the spend of the steps it finished

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k stopped_run` runs a Kilo stage attempt whose child prints one `step_finish` event and then reaches the stage deadline
- **THEN** the spend ledger holds the record of that event and the attempt ends as `timeout` with the request, tool call and token counts of that event

#### Scenario: A SIGTERM stop keeps the spend of the steps it finished

- **WHEN** `uv run pytest -n 4 tests/roadmap/stage/test_roadmap_stage_engine_kilo.py -k sigterm_stop` runs the engine with a real child that prints one `step_finish` event and then sends SIGTERM to its parent
- **THEN** the engine raises `AttemptKilled` and the spend ledger holds the record of that event
