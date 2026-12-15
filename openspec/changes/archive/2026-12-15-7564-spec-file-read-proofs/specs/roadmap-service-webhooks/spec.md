## MODIFIED Requirements

### Requirement: The consumer takes the pull request, review, check and release events
The event set of the roadmap consumer, `CONST_ROADMAP_WEBHOOK_EVENTS`, SHALL hold `issues`, `pull_request`, `pull_request_review`, `check_suite`, `issue_comment` and `release`, and step 8 of the roadmap-service runbook, `docs/CLUSTER.md`, SHALL name the same events. `CONST_ROADMAP_INTAKE_BATCH_KEYS` SHALL hold no comment key and no release key, so a comment and a release run no intake batch.

#### Scenario: The event set holds the pull, review and check events
- **WHEN** a test reads `CONST_ROADMAP_WEBHOOK_EVENTS`
- **THEN** the set holds `issues`, `pull_request`, `pull_request_review`, `check_suite` and `issue_comment`

#### Scenario: The runbook step and the event set name the same events
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** each event of the set is named in that step

#### Scenario: The event set holds the pull, review, check and release events
- **WHEN** a test reads `CONST_ROADMAP_WEBHOOK_EVENTS`
- **THEN** the set holds `issues`, `pull_request`, `pull_request_review`, `check_suite`, `issue_comment` and `release`
