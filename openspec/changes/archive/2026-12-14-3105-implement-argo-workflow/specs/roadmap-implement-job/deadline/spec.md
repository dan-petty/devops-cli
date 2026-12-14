## MODIFIED Requirements

### Requirement: A run that makes no progress ends at the stall time
When the log of an annotated Job or active implement Workflow has not changed for `roadmap.implement.deadline_stall_seconds`, measured from the time in `roadmap.devops-cli/progress-at`, the Service SHALL set `activeDeadlineSeconds` to the seconds since start (for a Job) or patch `spec.shutdown` to `Terminate` (for a Workflow), set the annotation `roadmap.devops-cli/stalled`, and log the stall. The report comment of a unit that has the annotation SHALL say that the unit stalled and name the stall time.

#### Scenario: A replay that makes none
- **WHEN** the Job log does not change for the stall time and a round runs
- **THEN** the Job spec holds a deadline equal to the seconds since the start, and the annotation `roadmap.devops-cli/stalled` is set

#### Scenario: A silent wait below the stall time
- **WHEN** the Job log does not change for less than the stall time
- **THEN** the Service changes no deadline

#### Scenario: An empty log
- **WHEN** the Job log is empty and the stall time has not passed
- **THEN** the Service changes no deadline

#### Scenario: The report names the stall
- **WHEN** a round reports a Job or Workflow that ended and has the annotation `roadmap.devops-cli/stalled`
- **THEN** the comment on the item names the stall time

#### Scenario: A stalled implement Workflow
- **WHEN** an annotated implement Workflow with a Running Pod node has no log change for the stall time and a round runs
- **THEN** the Service patches `spec.shutdown` to `Terminate` and sets the annotation `roadmap.devops-cli/stalled`

## ADDED Requirements

### Requirement: Queued implement Workflows are not stalled while waiting for synchronization
An implement Workflow that has no Pod node in phase `Running` (for example while waiting on its item mutex or `agent` semaphore) SHALL NOT be stalled or have its deadline patched until a step pod starts running.

#### Scenario: A queued Workflow waiting on the mutex
- **WHEN** an annotated implement Workflow has `has_running_pod` false and `progress-at` is older than the stall threshold
- **THEN** the Service patches nothing and logs no stall
