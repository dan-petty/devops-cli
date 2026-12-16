# Spec Delta

## MODIFIED Requirements

### Requirement: The rules read the series of the stage Jobs
Each rule of the roadmap Service on model requests, GitHub writes, GitHub throttles or web searches SHALL select `job=~"roadmap-service|roadmap-stage"`. `RoadmapServiceToolUnused` and the writes of `RoadmapServiceSelfDeliveriesHigh` SHALL select `job=~"roadmap-service|roadmap-.+"`. `RoadmapServiceGitHubRequestsHigh` SHALL read the Service alone. `RoadmapStageGitHubRequestsHigh` SHALL compare each stage Job `instance` with the budget of `service.github_requests_per_hour`.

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
