# Proposal: #9363

## Why

The test `test_review_verify_cli_command` in `tests/ai/test_verdict_writers.py` expects the verifier `human` after `devops review verify`. The command writes `agent` when `is_agent_caller()` is true, and an agent tool sets the marker in its shell. The test failed in every agent shell and passed in CI, which has no marker (#9363).

## What Changes

The test runs with the `person_caller` fixture of `tests/support/agent_markers.py`, as the adjudication tests do. No file in `src` changes, and no requirement changes.

## Capabilities

### Modified Capabilities

None. The change touches one test.

## Impact

- `tests/ai/test_verdict_writers.py`

## Feasibility

Confirmed with `uv run pytest tests/ai/test_verdict_writers.py` inside an agent tool: one failure before the change, 16 passes after it.

## Existing Tool Considered

The `person_caller` fixture of this repository covers the need, so no new code is built.
