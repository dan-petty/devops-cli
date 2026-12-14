## MODIFIED Requirements

### Requirement: The stage Job holds its budgets
The entry point SHALL set one model call slot, install the shared GitHub request windows of its installation reading `service.github_requests_per_hour`, and plan with a time budget of `roadmap.stage.time_budget_seconds` cut to `roadmap.stage.job_deadline` less 1800 seconds. The settings SHALL refuse a time budget above 9000 or not above `roadmap.mcp.timeout_seconds`.

#### Scenario: The budgets of a run
- **WHEN** a stage Job plans an item with a shared request budget of 1 (`service.github_requests_per_hour`).
- **THEN** the process has one model call slot, the draft pull request takes the one place of the budget, and the next request waits.

#### Scenario: The time that is left
- **WHEN** the deadline of the Job ends 3000 seconds from now and the setting is 9000.
- **THEN** the time budget is 1200 seconds.

### Requirement: The rules read the series of the stage Jobs
Each rule of the roadmap Service that reads model requests, GitHub writes, GitHub throttles, or web searches SHALL select `job=~"roadmap-service|roadmap-stage"`. `RoadmapServiceToolUnused` SHALL select `job=~"roadmap-service|roadmap-stage|roadmap-implement|roadmap-fix-checks"`. `RoadmapServiceGitHubRequestsHigh` SHALL read the Service alone, and `RoadmapStageGitHubRequestsHigh` SHALL compare each stage Job `instance` against the shared budget of `service.github_requests_per_hour`.

#### Scenario: A rule reads the series of a stage Job
- **WHEN** the Service sends 300 GitHub requests and a stage Job 300 in an hour, with the shared budget of `service.github_requests_per_hour` (500)
- **THEN** neither request alert fires

#### Scenario: A stage Job near the shared budget
- **WHEN** a stage Job sends 960 GitHub requests in an hour with the shared budget of `service.github_requests_per_hour` (500)
- **THEN** `RoadmapStageGitHubRequestsHigh` fires

#### Scenario: Two concurrent stage Jobs below the shared budget
- **WHEN** two stage Job instances each send 420 GitHub requests in an hour with the shared budget of `service.github_requests_per_hour` (500)
- **THEN** `RoadmapStageGitHubRequestsHigh` does not fire

#### Scenario: The unused-tool rule reads the Coder Jobs
- **WHEN** a tool of the row `implement` has no call in 7 days and the Job `roadmap-implement` made runs in that time
- **THEN** `RoadmapServiceToolUnused` fires for that tool
