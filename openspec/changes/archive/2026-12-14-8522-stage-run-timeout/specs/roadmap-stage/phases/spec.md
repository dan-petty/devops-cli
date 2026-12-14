## MODIFIED Requirements

### Requirement: The separate phases share one time budget and one request budget
`prepare` SHALL write the GitHub requests that it sent and the end time of the time budget. That end time SHALL be at most the deadline of the Job less `CONST_ROADMAP_STAGE_JOB_MARGIN_SECONDS`. The Coder agent phase SHALL pass the seconds left as `timeout=` to `Agent.run_sync` so it stops at that end time. `publish` SHALL count the requests of `prepare` in its budget. A SIGTERM in the agent phase SHALL write no check-in.

#### Scenario: An agent phase past its time budget
- **WHEN** the agent phase starts after the end time of the budget
- **THEN** it makes no model call and writes the end `timeout`, and `publish` checks in with the result `deadline` and exits 143

#### Scenario: A hanging model call past its time budget
- **WHEN** a Coder model call hangs past the end time of the budget
- **THEN** the run timeout stops the call, the agent phase records one model request and writes the end `timeout`

#### Scenario: A SIGTERM in the agent phase
- **WHEN** the agent phase gets a SIGTERM during the run
- **THEN** it exits with the status of its class and writes no check-in on the item
