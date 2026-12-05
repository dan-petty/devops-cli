## MODIFIED Requirements

### Requirement: Runbook entry
`RoadmapServiceDecisionFallbackHigh` SHALL have a row in the Alerting table of `k8s/README.md` and in the Roadmap service alert table of `docs/CLUSTER.md` naming its threshold, severity, and runbook action.

#### Scenario: The docs check accepts the alert rows
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` runs
- **THEN** The docs check exits 0 and reports no error.
