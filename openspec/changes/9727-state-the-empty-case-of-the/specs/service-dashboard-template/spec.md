# Spec Delta

## ADDED Requirements

### Requirement: Every generated visualisation panel states its empty case

Each visualisation panel that `src/devops_cli/grafana/service_dashboard.py` builds SHALL set a non-empty `fieldConfig.defaults.noValue`. A row panel, which holds no field configuration, is exempt.

#### Scenario: A generated dashboard states the empty case of every panel

- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k test_every_generated_panel_states_its_empty_case` runs `test_every_generated_panel_states_its_empty_case` on the dashboard that `service_dashboard()` builds from the test spec with the field `repo` set
- **THEN** the test passes, the report holds no warning, and each visualisation panel of the dashboard holds a non-empty `fieldConfig.defaults.noValue`

## MODIFIED Requirements

### Requirement: The stat tiles state their empty case

The stat tile of a generated service dashboard that reads a counter SHALL set `fieldConfig.defaults.noValue`: `No requests in range` on the SLI, the error budget and the burn rate tiles, and `No CPU usage in range` on the headroom tile of the CPU resource, because only the CPU use query applies `rate()` to a counter. Each other stat tile, the headroom tile of the memory resource and the SLO target tile included, SHALL set `No data in the selected range.`, because the lint reports each panel with a query target and no text.

#### Scenario: A generated dashboard passes the empty-case rule

- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k stat_tiles_state_their_empty_case` lints the dashboard that `service_dashboard()` builds from the test spec with the field `repo` set
- **THEN** the report holds no warning, and each stat tile of the dashboard that reads a counter holds a `noValue` text, the tile `Headroom: CPU under the limit` holds `No CPU usage in range`, and the tile `Headroom: memory under the limit` holds `No data in the selected range.`
