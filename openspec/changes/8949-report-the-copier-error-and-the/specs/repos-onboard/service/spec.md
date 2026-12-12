# Spec Delta

## ADDED Requirements

### Requirement: A failed render keeps the full output in the log

When the baseline render fails, the onboard run SHALL keep the full masked copier output on the error and SHALL log it once at WARNING from the logger `devops_cli.github.onboard.run`. The render SHALL write no log. The reason in the onboarding issue SHALL stay the cut error detail.

#### Scenario: One warning holds the full output

- **WHEN** a test in `tests/github/onboard/test_onboard_baseline.py` runs the onboard run with a failed render and captures the log records
- **THEN** exactly one WARNING record comes from `devops_cli.github.onboard.run`, it holds the full masked output, and `uv run pytest tests/github/onboard/test_onboard_baseline.py -q` passes

#### Scenario: A render failure with no output

- **WHEN** the render fails before it writes output, as when `copier` is not on PATH
- **THEN** the run logs no WARNING for that failure, and the onboarding issue still lists the `not readable` status and the agent step that installs `copier` (`BaselineUnreadableError` holds an `AgentStep` for this error, no person step)
