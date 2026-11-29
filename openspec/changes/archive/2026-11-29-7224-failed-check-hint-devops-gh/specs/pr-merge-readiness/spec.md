## ADDED Requirements

### Requirement: Failed-check hint uses devops gh
The failed-check hint SHALL print `devops gh run view --log-failed <run_id>` and SHALL NOT print a bare `gh run view` command.

#### Scenario: Monitor reports a failed check
- **WHEN** `devops pr monitor` exits with a failed check and no known run id
- **THEN** the warning line equals `Inspect failed job logs via: devops gh run view --log-failed <run_id>`

### Requirement: Check-readiness hint uses devops gh
The check-readiness failed-check hint SHALL name `devops gh run view` and SHALL NOT name bare `gh run view`.

#### Scenario: Check-readiness reports a failed check
- **WHEN** `devops pr check-readiness` reports a failed check
- **THEN** the warning output contains `devops gh run view --log-failed <run_id>` and no line starts with `Inspect failed job logs via: gh run view`

### Requirement: Catalog message holds the hint
The failed-check hint SHALL be defined in `MESSAGES.pr.failed_check_log_hint` and formatted with `{run_id}`.

#### Scenario: Catalog formatting
- **WHEN** the failed-check hint is rendered with `run_id="<run_id>"`
- **THEN** the formatted string equals `MESSAGES.pr.failed_check_log_hint.format(run_id="<run_id>")`
