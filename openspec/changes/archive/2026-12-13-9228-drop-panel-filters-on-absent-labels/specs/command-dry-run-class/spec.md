# Spec Delta

## MODIFIED Requirements

### Requirement: grafana-request-plans
Eight commands in `grafana` SHALL carry the `request-plan` dry-run class:
`grafana alert-rules list`, `grafana dashboards export`, `grafana dashboards import`, `grafana dashboards lint`, `grafana dashboards list`, `grafana dashboards sync`, `grafana datasources list`, and `grafana search`.
Under dry run, each command makes zero HTTP or network requests and outputs its planned requests.

#### Scenario: Dry run on grafana alert-rules list
- **WHEN** user executes `devops grafana alert-rules list --dry-run`
- **THEN** no external request is made and the planned alert rules query is printed

#### Scenario: Dry run on grafana dashboards list
- **WHEN** user executes `devops grafana dashboards list --dry-run`
- **THEN** no external request is made and the planned dashboard search request is printed

#### Scenario: Dry run on grafana datasources list
- **WHEN** user executes `devops grafana datasources list --dry-run`
- **THEN** no external request is made and the planned datasources query is printed

#### Scenario: Dry run on grafana dashboards lint with the live option
- **WHEN** `uv run pytest tests/commands/test_telemetry_monitoring_dry_run.py tests/grafana/test_dashboards_live_label.py -k "dashboards_lint or dry_run_flag"` runs `devops grafana dashboards lint --live --dry-run` on a test dashboard
- **THEN** the command declares `--dry-run`, lints the local files, makes no external request, and prints one planned `GET /api/v1/labels` request for each distinct `devops_cli_` metric

## REMOVED Requirements

### Requirement: grafana-no-external-request
**Reason**: `grafana dashboards lint` sends `GET /api/v1/labels` reads under `--live`, so it carries the class `request-plan` and declares `--dry-run`.
**Migration**: Run `devops grafana dashboards lint --live --dry-run` to see the planned requests. The requirement `grafana-request-plans` holds the rule, and the lint of local files runs under dry run as before.
