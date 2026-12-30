# Spec Delta

## REMOVED Requirements

### Requirement: Alert description and daily budget documentation
**Reason**: One part of the requirement asks for words of `docs/roadmap/model-budget.md`, which no program reads. The text of the alert is behavior and stays.
**Migration**: The requirement `The key limit alert names the budget and its reset` holds the alert.

## ADDED Requirements

### Requirement: The key limit alert names the budget and its reset
`RoadmapProviderKeySpendLimit` SHALL name a spent gateway budget and its period reset without adding a new alert.

#### Scenario: Alerting checks pass
- **WHEN** `uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py` runs
- **THEN** it exits 0
