## ADDED Requirements

### Requirement: The stalled items description names a throttle wait
The description of `devops_cli_roadmap_stalled_items` SHALL say that an item that waits behind the stage or implement limit is not stalled. `docs/TELEMETRY.md` SHALL hold the same text.

#### Scenario: The stalled description names the throttle wait
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both the instrument description and `docs/TELEMETRY.md` say that a throttle wait is not stalled
