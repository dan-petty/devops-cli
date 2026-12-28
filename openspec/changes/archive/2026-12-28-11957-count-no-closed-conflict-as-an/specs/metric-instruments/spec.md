# Spec Delta

## ADDED Requirements

### Requirement: The conflict gauge description names the active-peer rule
The description of `devops_cli_brain_conflicts_open` in `INSTRUMENTS` SHALL state that the gauge counts active brain entries that have at least one active entry in `conflict_with`, by kind. `docs/TELEMETRY.md` SHALL hold the generated description.

#### Scenario: The instrument text states the rule
- **WHEN** An offline test in `tests/telemetry/test_telemetry_instruments.py` reads the description of `BRAIN_CONFLICTS_OPEN`.
- **THEN** The description states that an entry counts only when `conflict_with` names an active entry.

#### Scenario: The telemetry reference matches the instrument
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs.
- **THEN** The hook exits 0 and `docs/TELEMETRY.md` holds the generated description with the active-peer rule.
