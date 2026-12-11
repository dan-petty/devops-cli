# roadmap-incident Delta Specification

## ADDED Requirements

### Requirement: Incident row clones and feeds repository SLO budgets
The `incident` row MUST set `needs_clone=True`, and `_run_incident_adapter` SHALL pass 28-day `slo_budget_states` (`slo`, `budget_used_percent`, `events`) read from the clone into `run_incident_job` with `include_global_triggers=False` and `include_slo_triggers=True`.

#### Scenario: Spent repository SLO budget triggers incident signal
- **WHEN** `_run_incident_adapter` runs with a clone path while `read_slo_budgets` returns a spent SLO (`web/requests-availability`, `budget_used_percent=100.0`, `events=100`)
- **THEN** `run_incident_job` receives `slo_budget_states` with `slo`, `budget_used_percent`, and `events`, and `evaluate_slo_budget_triggers` emits signal `slo_budget`
