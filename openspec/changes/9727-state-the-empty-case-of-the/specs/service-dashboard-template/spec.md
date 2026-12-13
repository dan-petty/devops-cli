# Spec Delta

## ADDED Requirements

### Requirement: Every generated visualisation panel states its empty case

Each visualisation panel that `src/devops_cli/grafana/service_dashboard.py` builds SHALL set a non-empty `fieldConfig.defaults.noValue`. A row panel, which holds no field configuration, is exempt.

#### Scenario: A generated dashboard states the empty case of every panel

- **WHEN** `uv run pytest -n 4 tests/grafana/test_service_dashboard.py -k empty_case` runs `test_every_generated_panel_states_its_empty_case` on the dashboard that `service_dashboard()` builds from the test spec with the field `repo` set
- **THEN** the test passes, the report holds no warning, and each visualisation panel of the dashboard holds a non-empty `fieldConfig.defaults.noValue`
