## MODIFIED Requirements

### Requirement: The rules read the series of the stage Jobs
Each rule of the roadmap Service that reads model requests, GitHub writes, GitHub throttles, or web searches SHALL select `job=~"roadmap-service|roadmap-stage"`. `RoadmapServiceToolUnused` SHALL select `job=~"roadmap-service|roadmap-stage|roadmap-implement|roadmap-fix-checks"`. `RoadmapServiceGitHubRequestsHigh` SHALL read the Service alone, and `RoadmapStageGitHubRequestsHigh` SHALL compare each stage Job `instance` against one stage Job budget.

#### Scenario: A rule reads the series of a stage Job
- **WHEN** the Service sends 300 GitHub requests and a stage Job 300 in an hour, with a Service budget of 500 and a stage budget of 1000
- **THEN** neither request alert fires

#### Scenario: A stage Job near its own budget
- **WHEN** a stage Job sends 960 GitHub requests in an hour with a budget of 1000
- **THEN** `RoadmapStageGitHubRequestsHigh` fires

#### Scenario: Two concurrent stage Jobs below each Job budget
- **WHEN** two stage Job instances each send 600 GitHub requests in an hour with a stage budget of 1000
- **THEN** `RoadmapStageGitHubRequestsHigh` does not fire

#### Scenario: The unused-tool rule reads the Coder Jobs
- **WHEN** a tool of the row `implement` has no call in 7 days and the Job `roadmap-implement` made runs in that time
- **THEN** `RoadmapServiceToolUnused` fires for that tool
