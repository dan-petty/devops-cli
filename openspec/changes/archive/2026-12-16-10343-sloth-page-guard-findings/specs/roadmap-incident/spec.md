## ADDED Requirements

### Requirement: A Sloth page alert needs more than one failed event
The incident of a Sloth page alert SHALL be filed only when the error query of its spec, over `burn_rate_hours` and rounded, counts 2 or more for its series. For a counter SLI these are the failed events of that time. The SLI of `runner-jobs/duration` counts the slow Job objects that still exist.

#### Scenario: One failed event in the last hour
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k in_the_last_hour` runs the step while the series holds 500 events and 1 failed event
- **THEN** no issue opens

#### Scenario: A repo label that is no repository
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k no_repository_name` runs the step for an alert with the `repo` label `other`
- **THEN** the incident opens, names a repository that is not public, and reads no repository

### Requirement: The incident names only a public repository
The body of the incident of a Sloth page alert with a `repo` label SHALL name the repository only when GitHub says that it is public. A private repository, and a failed read, SHALL read as a repository that is not public.

#### Scenario: A public and a private repository
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k public_repository` runs the step for a public and for a private repository
- **THEN** the body names the public repository, and it does not name the private one

## MODIFIED Requirements

### Requirement: The incident step fails when it cannot count the events
When `prometheus.url` is not set, the Prometheus read fails, or `--slo-dir` holds no spec with the `sloth_id` of a page alert, the step SHALL file no incident for that alert, SHALL file the incidents of the signals that it could judge, and SHALL then exit 1 with one error line.

#### Scenario: Prometheus refuses the read, or no spec matches
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k cannot_count` runs the step while such a page alert and a critical alert fire
- **THEN** the issue of the critical alert opens and the step exits 1

#### Scenario: A later alert after a failed count
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k after_a_failed_count` runs the step while Prometheus refuses the count of the first SLO
- **THEN** the incident of the second SLO opens, the refused count is read one time, and the step exits 1

#### Scenario: No Prometheus URL
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k without_a_prometheus_url` runs the step with no `prometheus.url`
- **THEN** the step exits 1 and the error names `prometheus.url`

#### Scenario: Dry run
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k events_read` runs the step with `--dry-run` while `prometheus.url` is set
- **THEN** the output names the Prometheus read, and the step sends no request
