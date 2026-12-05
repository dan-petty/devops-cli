## MODIFIED Requirements

### Requirement: The product dashboards follow the design colors
Each of the product dashboard JSON files under `k8s/devops/dashboards/` MUST hold no color outside the allowlist, no color mode outside the four allowed modes, no `fillOpacity` other than 0 on a time series that draws lines, and one unit on each `timeseries` and `stat` panel.

#### Scenario: The k8s row lints the product dashboards
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the branch
- **THEN** the check reports no color, color-mode, fill or unit finding for the dashboards
