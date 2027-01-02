## ADDED Requirements

### Requirement: The check in any repository
`.github/workflows/agent-safety-check.yml` SHALL write the report on the repository that runs it to the page of the run, from the published runner image pinned by its digest. Its job SHALL have read access to the contents and no other, SHALL make no checkout, and SHALL give the container no folder of the runner and no Linux capability. The guide `docs/AGENT_SAFETY_CHECK.md` SHALL give the same file, so that another repository runs it with no change.

#### Scenario: The guide and the workflow
- **WHEN** a test reads the file in the guide and the workflow
- **THEN** the two are equal

#### Scenario: The report of a run
- **WHEN** a test runs the step of the job with a stand-in for `docker` that prints a report
- **THEN** the page of the run holds the report, and the stand-in got the token only by the name of its variable

#### Scenario: A repository that the check cannot read
- **WHEN** the stand-in prints a report and exits 1
- **THEN** the page of the run holds the report, and the step fails
