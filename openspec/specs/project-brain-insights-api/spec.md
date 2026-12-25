# project-brain-insights-api Specification

## Purpose

The `Project brain` row of the roadmap pipeline dashboard and the key of the weekly brain entries.

## Requirements

### Requirement: Roadmap pipeline Project brain row
`k8s/devops/dashboards/roadmap-pipeline.json` SHALL contain a collapsed `Project brain` row with task runs by result, time since last task success, and Loki `audit_change` logs using `${loki_datasource}`.

#### Scenario: Dashboard lint passes
- **WHEN** `devops grafana dashboards lint k8s/devops/dashboards/roadmap-pipeline.json` runs
- **THEN** it reports 0 errors

### Requirement: Weekly entries key uses canonical brain_store format
`brain_weekly.entries_key(repo)` SHALL delegate to `brain_store.entries_key(repo)` and return `roadmap:v1:brain-entries:<owner>/<name>`.

#### Scenario: Repository key format
- **WHEN** `brain_weekly.entries_key("example-org/project")` runs
- **THEN** it returns `"roadmap:v1:brain-entries:example-org/project"`
