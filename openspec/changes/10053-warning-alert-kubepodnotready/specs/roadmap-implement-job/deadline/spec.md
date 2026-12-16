# Spec Delta

## MODIFIED Requirements

### Requirement: Queued implement Workflows are not stalled while waiting for synchronization

An implement Workflow that has no step pod in phase `Pending`, `Running` or `Unknown` (for example while waiting on its item mutex or `agent` semaphore) SHALL NOT be stalled or have its deadline patched until a step pod starts, and the Service SHALL patch nothing on it. A Workflow whose step pod stays in phase `Pending` or `Unknown` is stopped by the requirement `A Workflow whose pod stays Pending or Unknown is stopped`.

#### Scenario: A queued Workflow waiting on the mutex
- **WHEN** an annotated implement Workflow has no Pod node and no pod in phase `Pending` or `Unknown`, and `progress-at` is older than the stall threshold
- **THEN** the Service patches nothing and logs no stall

## ADDED Requirements

### Requirement: A Workflow whose pod stays Pending or Unknown is stopped

The Service SHALL stop an implement Workflow when a pod of it is in phase `Pending` or `Unknown` and was created `CONST_ROADMAP_IMPLEMENT_PENDING_POD_SECONDS` (600) seconds or more before the round: it SHALL patch `spec.shutdown` to `Terminate`, set `roadmap.devops-cli/pod-pending` to the seconds since the creation, and log the Workflow, the phase and the seconds. It SHALL leave alone a Workflow it did not make, one with the annotation, and one whose pods the API refuses to list.

#### Scenario: A Pending pod at the pending time
- **WHEN** an annotated implement Workflow runs with a pod in phase `Pending` that was created 600 seconds before the round
- **THEN** the Service patches `spec.shutdown` to `Terminate`, sets the annotation `roadmap.devops-cli/pod-pending` to `600`, and logs the Workflow, the phase `Pending` and `600`

#### Scenario: A Pending pod before the pending time
- **WHEN** the pod was created 599 seconds before the round
- **THEN** the Service patches nothing

#### Scenario: A pod in unknown phase
- **WHEN** the pod is in phase `Unknown` and was created 600 seconds before the round
- **THEN** the Service patches `spec.shutdown` to `Terminate` and sets the annotation `roadmap.devops-cli/pod-pending`

#### Scenario: A pod that ended
- **WHEN** the Workflow has no pod in phase `Pending` or `Unknown` and one pod in phase `Succeeded`
- **THEN** the Service patches nothing

#### Scenario: A Workflow that already has the annotation
- **WHEN** the Workflow has the annotation `roadmap.devops-cli/pod-pending` and its pod is still in phase `Pending` 600 seconds after its creation
- **THEN** the Service patches nothing

#### Scenario: A Workflow that the Service did not make
- **WHEN** an implement Workflow has no `roadmap.devops-cli/progress-at` annotation and its pod stays in phase `Pending` for 600 seconds
- **THEN** the Service patches nothing

#### Scenario: A Workflow whose pods the API refuses to list
- **WHEN** the list of the pods of the Workflow fails and the round runs
- **THEN** the round raises no error and the Service patches nothing

### Requirement: The report names the pod-pending stop

The report of a Workflow that carries the annotation `roadmap.devops-cli/pod-pending` SHALL name the seconds in the comment of the item and SHALL stop the item as a Workflow that ended without a result, with `implement.stopped` equal to `job`, so the item stays Blocked until a clear rule, such as the comment `implement: retry`, clears the stop.

#### Scenario: A stopped Workflow is reported
- **WHEN** the Workflow that the Service stopped ends Failed, no continuation is left, and a round reports it
- **THEN** the comment of the item names `600` seconds, the item is Blocked with `implement.stopped` equal to `job`, and the next round creates no Job until the comment `implement: retry`
