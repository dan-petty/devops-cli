## ADDED Requirements

### Requirement: Job success row charts the soft-cap extensions
The row `Roadmap job success` of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL contain the panels `Outcomes: soft-cap extensions (7 d)` and `Outcomes: soft-cap extension success share (7 d)`. Both SHALL read the `decision outcome` lines of the points `implement.repair_rounds`, `fix_conflict.soft_cap_rounds` and `refine.max_tries` in Loki over 7 days, grouped by `point`. The first SHALL count the lines, and the second SHALL divide the lines with the result `success` by all of them.

#### Scenario: Dashboard lint accepts the panels
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** the command exits 0 with no error and no warning

#### Scenario: A point with outcome lines
- **WHEN** a soft-cap point wrote 4 `decision outcome` lines in 7 days and 3 have the result `success`
- **THEN** the first panel shows 4 for that point and the second shows 0.75

#### Scenario: A point with no success
- **WHEN** a soft-cap point wrote 2 `decision outcome` lines in 7 days and both have the result `failure`
- **THEN** the first panel shows 2 for that point and the second shows 0, not a missing bar
