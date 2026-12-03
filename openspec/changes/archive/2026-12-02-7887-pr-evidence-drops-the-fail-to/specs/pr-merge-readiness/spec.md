## MODIFIED Requirements

### Requirement: The latest run of each check counts, except a skipped run of a named check
`read_check_runs`, the REST reader of the roadmap readiness rows, SHALL keep only the latest run of each check, whatever its conclusion. A check SHALL be the name of the run and the id of the app that reports it. The time of a run SHALL be its `started_at`, else its `completed_at`. A run with no time, and each run at the latest time of its check, SHALL stay. A skipped run of a check that the caller names SHALL NOT replace a passed run of it.

#### Scenario: A newer run passes after an older run failed
- **WHEN** the head commit has a failed run of Fail-to-Pass Check and a newer passed run of it in another check suite
- **THEN** `read_check_runs` keeps only the passed run

#### Scenario: A newer run fails after an older run passed
- **WHEN** the head commit has a passed run of Fail-to-Pass Check and a newer failed run of it
- **THEN** `read_check_runs` keeps only the failed run, and the checks do not pass

#### Scenario: A newer run still runs
- **WHEN** a check has a passed run and a newer run that still runs
- **THEN** the check is pending

#### Scenario: Two apps report a check of one name
- **WHEN** one app reports a failed run of a check, and another app reports a newer passed run of a check with the same name
- **THEN** both runs stay, and the checks do not pass

#### Scenario: A named check keeps its passed run over a newer skipped run
- **WHEN** the head commit has a passed run of Fail-to-Pass Check and a newer skipped run of it, and the caller names Fail-to-Pass Check
- **THEN** `read_check_runs` keeps the passed run of Fail-to-Pass Check and no skipped run of it

#### Scenario: A newer skipped run of an unnamed check stays
- **WHEN** the head commit has a passed run of Lint and a newer skipped run of it, and the caller names only Fail-to-Pass Check
- **THEN** `read_check_runs` keeps the skipped run of Lint and no passed run of it

## RENAMED Requirements

- FROM: `### Requirement: Only the latest run of each check counts`
- TO: `### Requirement: The latest run of each check counts, except a skipped run of a named check`
