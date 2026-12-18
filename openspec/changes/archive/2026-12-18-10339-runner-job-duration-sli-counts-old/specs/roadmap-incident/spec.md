## MODIFIED Requirements

### Requirement: A Sloth page alert needs more than one failed event
The incident of a Sloth page alert SHALL be filed only when the error query of its spec, over `burn_rate_hours` and rounded, counts 2 or more for its series. For a counter SLI these are the failed events of that time. For `runner-jobs/duration` these are the slow Jobs that ended in that time.

#### Scenario: One failed event in the last hour
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k in_the_last_hour` runs the step while the series holds 500 events and 1 failed event
- **THEN** no issue opens

#### Scenario: A repo label that is no repository
- **WHEN** `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py -k no_repository_name` runs the step for an alert with the `repo` label `other`
- **THEN** the incident opens, names a repository that is not public, and reads no repository
