# Spec Delta

## MODIFIED Requirements

### Requirement: Each counter panel states its empty case

Each panel with a query target in the seven dashboards SHALL set a non-empty `noValue`: the 48 panels of #9527 keep their count (`0`), share, or `No events in range` text, and each other panel with a target SHALL set `No data in the selected range.` Panels blocked by `dan-petty/homelab#293` SHALL name that issue in their description and state their empty case.

#### Scenario: The counter panels of the seven dashboards

- **WHEN** `grep -c '"noValue"' k8s/devops/dashboards/*.json` runs
- **THEN** the counts are `ai-spend.json` 19, `devops-ai-rag.json` 12, `devops-cli.json` 17, `project-brain.json` 21, `project-metrics.json` 18, `roadmap-pipeline.json` 25 and `roadmap-service-telemetry.json` 50, one for each panel with a query target

### Requirement: The seven dashboards pass every empty-case rule

The seven dashboards under `k8s/devops/dashboards/` SHALL pass `devops grafana dashboards lint` with zero errors and zero warnings.

#### Scenario: Lint the product dashboards

- **WHEN** `uv run devops grafana dashboards lint k8s/devops/dashboards` runs
- **THEN** the command exits 0 and prints `Linted 7 dashboard(s), 196 panel(s): 0 error(s), 0 warning(s).`
