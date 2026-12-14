# Spec Delta

## ADDED Requirements

### Requirement: A cancellation probe stops the child
`ProcessRunner` SHALL accept a keyword-only cancellation probe for a run. While the child runs, it SHALL poll the probe. When the probe raises, it SHALL stop the child process tree and re-raise the probe's error.

#### Scenario: A probe raises during a child run
- **WHEN** `uv run pytest -q tests/core/test_process_cancellation.py` runs a child that sleeps and a probe that raises after two polls
- **THEN** the child process tree ends and the runner raises the probe's error.
