# Spec Delta

## ADDED Requirements

### Requirement: The stat tiles state their empty case

The stat tile of a generated service dashboard that reads a counter SHALL set `fieldConfig.defaults.noValue`: `No requests in range` on the SLI, the error budget and the burn rate tiles, and `No CPU usage in range` on the headroom tile of the CPU resource, because only the CPU use query applies `rate()` to a counter. The headroom tile of the memory resource reads a gauge and SHALL set no text. A tile whose query cannot return no series SHALL set no text.

#### Scenario: A generated dashboard passes the empty-case rule

- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k stat_tiles_state_their_empty_case` lints the dashboard that `service_dashboard()` builds from the test spec with the field `repo` set
- **THEN** the report holds no warning, and each stat tile of the dashboard that reads a counter holds a `noValue` text, the tile `Headroom: CPU under the limit` holds `No CPU usage in range`, and the tile `Headroom: memory under the limit` holds none
