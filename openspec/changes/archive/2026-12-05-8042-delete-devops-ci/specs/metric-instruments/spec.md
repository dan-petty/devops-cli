## MODIFIED Requirements

### Requirement: The inbox gauge is declared and documented
The instruments module SHALL declare `devops_cli_roadmap_inbox_items` as a gauge with unit `1` and list it in `INSTRUMENTS`. The description SHALL name the labels `repo` and `kind`. The telemetry document SHALL list the gauge with its kind and unit.

#### Scenario: The instrument list holds the inbox gauge
- **WHEN** The telemetry instruments are listed
- **THEN** The list holds `devops_cli_roadmap_inbox_items` with kind Gauge, unit `1` and a description naming `repo` and `kind`, and `uv run devops docs check` reports no error

### Requirement: The item, branch and worktree values stay off the Service series
No series of the Service metrics SHALL carry a label named item, branch or worktree.

#### Scenario: The Service series of the metrics registry
- **WHEN** `uv run pytest -n 4 tests/telemetry/test_service_counter_series.py` runs.
- **THEN** The case `test_no_service_series_carries_an_item_branch_or_worktree_label` primes the Service counters, walks each sample of the metrics registry, and finds no label named item, branch or worktree on any of them.
