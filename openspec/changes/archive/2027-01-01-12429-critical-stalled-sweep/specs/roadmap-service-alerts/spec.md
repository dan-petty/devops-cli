## RENAMED Requirements

- FROM: `### Requirement: Failed jobs and a stalled sweep warn`
- TO: `### Requirement: Failed jobs warn and a stalled sweep is critical`

## MODIFIED Requirements

### Requirement: The roadmap Service has its own alert group

The rule group `roadmap-service` in `k8s/devops/monitoring/prometheus-rules-values.yaml` SHALL hold the critical alert `RoadmapSweepStalled` and the warning alerts `RoadmapServiceGitHubThrottled`, `RoadmapServiceJobsFailing`, `RoadmapServiceRestarted`, `RoadmapServiceUnavailable`, `RoadmapServiceGitHubRequestsHigh` and `RoadmapServiceModelRequestsHigh`, and promtool SHALL accept them.

#### Scenario: promtool reads the rules

- **WHEN** `promtool check rules` runs over the alert rules of the values file
- **THEN** it accepts each expression and each annotation template, the throttle alert holds the severity `warning`, and the stalled sweep alert holds the severity `critical`

### Requirement: Failed jobs warn and a stalled sweep is critical
`RoadmapServiceJobsFailing` SHALL fire with warning severity after 30 minutes when `repo_lane_row:devops_cli_service_jobs_total:increase1h` is above 0 for `result="error"` with no `result="success"` for the same `repo` and `row` (#4574). `RoadmapSweepStalled` SHALL fire with critical severity when no reconcile sweep of a repository completed in 15 minutes and this state lasts for 25 minutes.

#### Scenario: A row whose new error series reaches 3
- **WHEN** `promtool test rules` evaluates a recorded error series of one repository and row that reaches 3 in the hour with no recorded success
- **THEN** `RoadmapServiceJobsFailing` fires with that repository and row after 30 minutes

#### Scenario: A sweep with no success for 40 minutes
- **WHEN** `promtool test rules` evaluates `devops_cli_roadmap_sweep_last_success_timestamp_seconds` for `job="roadmap-sweep"` that has not advanced for 40 minutes
- **THEN** `RoadmapSweepStalled` fires with the repository and severity `critical`

## ADDED Requirements

### Requirement: A store with no sentinel fires the stalled sweep alert
A sweep that finds no sentinel in `valkey-roadmap` SHALL end with exit 75, start no row and send no success time. `RoadmapSweepStalled` SHALL then fire with critical severity for each configured repository, until a sweep completes.

#### Scenario: A sweep with no sentinel
- **WHEN** `uv run pytest tests/commands/test_roadmap_sweep_guards.py -k no_sentinel` runs `devops roadmap sweep` on a store with no sentinel
- **THEN** the run ends with exit 75, starts no row and sends no success time

#### Scenario: An outage of 18 hours
- **WHEN** `promtool test rules` evaluates two configured repositories with no success time after minute 0
- **THEN** `RoadmapSweepStalled` is quiet at minute 35, and fires with severity `critical` for both repositories at minutes 40 and 1095
