## MODIFIED Requirements

### Requirement: Roadmap outcome panels
The `Roadmap Job Success` row of `k8s/devops/dashboards/roadmap-service-telemetry.json` SHALL hold these six panels and no other outcome or decision panel: `Outcomes: plan PRs per day by repository`, `Outcomes: tokens per plan PR`, `Outcomes: tokens per ready implement PR`, `Decisions: decisions per hour by point, resolver and band`, `Decisions: fallback share by point`, and `Decisions: rule and model agreement (7 d)`.

#### Scenario: Dashboard lint accepts the new panels
- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** The lint exits 0 and reports no error for `roadmap-service-telemetry.json`.

#### Scenario: List the panel names in the living spec
- **WHEN** `git grep -n -E "Outcomes:|Decisions:" -- openspec/specs/roadmap-outcome-monitoring/spec.md` runs
- **THEN** it prints `Outcomes: plan PRs per day by repository`, `Outcomes: tokens per plan PR`, `Outcomes: tokens per ready implement PR`, `Decisions: decisions per hour by point, resolver and band`, `Decisions: fallback share by point`, and `Decisions: rule and model agreement (7 d)`, and no other panel name.
