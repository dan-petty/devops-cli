## ADDED Requirements

### Requirement: The stuck alert description names an open dependency
The description of `RoadmapServiceItemStuck` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that an item with an open dependency does not count. The rule expression, `for` duration and severity SHALL stay unchanged.

#### Scenario: An item with an open dependency at zero
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` at 0 for phase `ready` over 1 hour while an item names an open dependency
- **THEN** the alert stays quiet, and the rule description says that an item with an open dependency does not count
