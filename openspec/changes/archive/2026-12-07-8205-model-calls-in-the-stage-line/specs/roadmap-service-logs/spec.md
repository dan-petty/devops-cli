# Spec Delta

## ADDED Requirements

### Requirement: The stage line holds the model calls of the agent run
The `stage` result line of an attempt that a stage Job ran SHALL hold `model_calls` with the count of model requests of the agent run, and `plan_calls=1`. A line of an attempt with no such count SHALL hold no `model_calls` field.

#### Scenario: An agent run with many requests
- **WHEN** `uv run pytest tests/roadmap/stage/test_roadmap_stage_publish.py` publishes an agent run with 154 requests
- **THEN** the line holds `result=staged`, `first_pass=true`, `plan_calls=1` and `model_calls=154`

#### Scenario: An outcome file that publish refuses
- **WHEN** `publish` refuses the outcome file of the agent
- **THEN** the line holds no `model_calls` field
