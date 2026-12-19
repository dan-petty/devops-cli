## ADDED Requirements

### Requirement: The stuck alert description names a throttle wait
The description of `RoadmapServiceItemStuck` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL say that an item that waits behind the stage or implement limit does not count. It SHALL still say that a parked item does not count and SHALL name `devops roadmap inbox --kind stalled`.

#### Scenario: A throttle wait at zero
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_stalled_items` at 0 for phase `ready` over 1 hour while an item waits behind the stage limit
- **THEN** the alert stays quiet, and the rule description says that a parked item and a throttle wait do not count
