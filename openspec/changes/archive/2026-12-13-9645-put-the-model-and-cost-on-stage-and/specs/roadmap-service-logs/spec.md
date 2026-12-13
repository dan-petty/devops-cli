## ADDED Requirements

### Requirement: The stage and implement lines hold the model and cost of the agent run
The `stage` and `implement` result lines of an attempt whose agent run the spend ledger counted SHALL hold `cost_usd_micros`, `models`, `input_tokens_p50`, `input_tokens_max`, `model` and `route`, with the names and the units of the lines of refine. The `implement` line SHALL hold `cost_usd_micros` from the tool marks that its runner recorded. A line of an attempt with no counted model request SHALL hold none of these fields, and SHALL hold no `cost_usd_micros=0` in their place.

#### Scenario: A stage agent run that the ledger counted
- **WHEN** `uv run pytest tests/roadmap/stage/test_roadmap_stage_publish.py` publishes an outcome with `cost_usd_micros=4200`, `models=1`, the input token counts, `model` and `route`
- **THEN** the line holds each of those fields with the same value

#### Scenario: A stage outcome with no usage
- **WHEN** `publish` reads an outcome that holds none of those fields
- **THEN** the line holds none of those fields

#### Scenario: An implement runner that recorded the cost
- **WHEN** the tool marks of the runner of an implement Job hold `cost_usd_micros=4200`
- **THEN** the line holds `cost_usd_micros=4200` next to `model`, `route`, `models`, `input_tokens_p50` and `input_tokens_max`
