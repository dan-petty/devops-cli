# Delta Specification: roadmap-stage/phases

## ADDED Requirements

### Requirement: The stage agent records spend for each model request
`build_stage_agent` SHALL attach `spend_capability("agent_run", "stage")` so each completed model request records one entry in the spend ledger with stage `stage`, including completed requests in runs that raise later.

#### Scenario: A stage agent writes one spend record per model request
- **WHEN** `build_stage_agent` runs against a test model for one or more model requests
- **THEN** the spend ledger holds one `agent_run` record with stage `stage` for each completed request

#### Scenario: A stage run that fails after the first request keeps the first spend record
- **WHEN** a stage agent phase completes a model request and raises on a follow-up request
- **THEN** the spend ledger retains the spend record for the completed request
