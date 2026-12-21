## ADDED Requirements

### Requirement: The stalled items description names an open dependency
The description of `devops_cli_roadmap_stalled_items` SHALL say that an item with an open dependency is not stalled. `docs/TELEMETRY.md` SHALL hold the same text.

#### Scenario: The stalled description names an open dependency
- **WHEN** `uv run pytest -n 4 tests/telemetry/test_telemetry_instruments.py` runs
- **THEN** both the instrument description and `docs/TELEMETRY.md` say that an open dependency is not stalled
