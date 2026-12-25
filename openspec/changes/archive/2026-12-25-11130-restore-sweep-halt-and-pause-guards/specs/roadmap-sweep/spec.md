# roadmap-sweep Delta

## ADDED Requirements

### Requirement: A refused identity writes the halt of the installation
When GitHub refuses the identity in the work of a repository, `devops roadmap sweep` and `devops roadmap metrics` SHALL write the halt of the installation of that repository to `valkey-roadmap`, SHALL write one error line that names the identity, the repository and the command that removes the halt, and SHALL end with status 1.

#### Scenario: GitHub answers with HTTP 401
- **WHEN** a request of a row, or of the metrics of a repository, gets HTTP 401 from GitHub
- **THEN** no other row and no other repository starts, `roadmap:v1:halt:<installation>` holds the identity and the repository, one error line names them, and the command ends with status 1

### Requirement: A run sends no GitHub request during a halt
Before the rows of each repository, `devops roadmap sweep` and `devops roadmap metrics` SHALL read `SharedState.round_hold()` of its installation. With a halt, the run SHALL send no GitHub request for that repository, SHALL write one warning that names the halt, SHALL send no success time, and SHALL end with status 0.

#### Scenario: A halt is in the store
- **WHEN** a test runs `devops roadmap sweep` and `devops roadmap metrics` with a halt of the installation in the store
- **THEN** each command sends 0 GitHub requests, starts no row and ends with status 0

#### Scenario: A person clears the halt
- **WHEN** `devops roadmap halt --clear --confirm` runs, and then the same command runs again
- **THEN** the command does the work of each repository

#### Scenario: Another pod writes the halt during a sweep
- **WHEN** a halt appears while a sweep runs its first repository
- **THEN** the sweep starts no row of the second repository

### Requirement: A sweep during the maintenance pause creates no unit
`devops roadmap sweep --skip-if-paused` SHALL run its rows also during the maintenance pause. The rows SHALL read the pause before each create, and SHALL create no Job and no Workflow during it. `WorkflowTemplate/roadmap-sweep` SHALL pass the option. A sweep without the option SHALL create its units.

#### Scenario: The pause starts between two rows
- **WHEN** a person sets the pause while the first row of a scheduled sweep, or of the sweep of an event, runs
- **THEN** the later rows run, they create 0 Jobs and 0 Workflows, and the command ends with status 0

#### Scenario: A manual sweep during the pause
- **WHEN** a person runs `devops roadmap sweep` with no pause option while the pause is in force
- **THEN** the rows create their units

### Requirement: A sweep in the pause names the event
When the pause is in force at the start of a sweep with `--skip-if-paused`, the sweep SHALL print one line with the end time of the pause and with the event of the sweep. The rows of the event SHALL run again at their interval after the pause.

#### Scenario: A retry comment during the pause
- **WHEN** the maintenance pause is in force, and the sweep of a trusted `implement: retry` comment runs
- **THEN** the rows run, the output names the event `issue_comment.retry`, and the command ends with status 0

### Requirement: A sweep that lost its lock ends its work on the repository
Before each row, the sweep SHALL ask `valkey-roadmap` whether it still owns the lock of the repository. When it does not, the sweep SHALL start no later row of that repository, SHALL write one error line that names the lock, SHALL send no success time for the repository, and SHALL end with status 1 after the other repositories.

#### Scenario: The lock is gone between two rows
- **WHEN** the key of the sweep lock goes away, or another sweep takes it, while a row runs
- **THEN** the next row of that repository does not start, and the next repository gets its work

## REMOVED Requirements

### Requirement: The maintenance pause names the event that it stops
**Reason**: A sweep during the pause now runs its rows and creates no unit, as #7454 decided.
**Migration**: Read "A sweep during the maintenance pause creates no unit" and "A sweep in the pause names the event".
