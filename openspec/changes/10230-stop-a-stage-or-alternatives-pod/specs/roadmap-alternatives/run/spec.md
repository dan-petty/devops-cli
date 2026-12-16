# Spec Delta

## ADDED Requirements

### Requirement: The alternatives row stops an alternatives Workflow whose pod stays Pending or Unknown

The row `alternatives` SHALL stop an alternatives Workflow of its repository whose pod is in phase `Pending` or `Unknown` and was created `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS` seconds or more before the round: it SHALL call the one watch `stop_pending_pod` of `implement_deadline.py`, patch `spec.shutdown` to `Terminate`, set `roadmap.devops-cli/pod-pending` to the age in seconds, and log the Workflow, the phase and the seconds. It SHALL patch no other alternatives Workflow.

#### Scenario: An alternatives pod at the pending time
- **WHEN** the `alternatives` row of the repository lists a running alternatives Workflow with a pod in phase `Pending` created `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS` seconds before the round, and the list of its pods succeeds
- **THEN** the row patches `spec.shutdown` to `Terminate` on that Workflow, sets the annotation `roadmap.devops-cli/pod-pending` to `900`, and logs the Workflow, the phase `Pending` and `900`

#### Scenario: An alternatives pod before the pending time
- **WHEN** the pod was created `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS` seconds less 1 before the round
- **THEN** the row patches nothing

#### Scenario: An alternatives pod in unknown phase
- **WHEN** the pod is in phase `Unknown` and was created `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS` seconds before the round
- **THEN** the row patches `spec.shutdown` to `Terminate` and sets the annotation `roadmap.devops-cli/pod-pending`

#### Scenario: An alternatives pod that ended
- **WHEN** the alternatives Workflow has no pod in phase `Pending` or `Unknown` and one pod in phase `Succeeded`
- **THEN** the row patches nothing

#### Scenario: An alternatives Workflow that already has the annotation
- **WHEN** the alternatives Workflow has the annotation `roadmap.devops-cli/pod-pending` and its pod is still in phase `Pending` after its creation by `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS` seconds
- **THEN** the row patches nothing

#### Scenario: An alternatives Workflow of another repository
- **WHEN** the list holds a running alternatives Workflow with no owner and repository label of the repository, and its pod is in phase `Pending` after its creation by `CONST_ROADMAP_ALTERNATIVES_PENDING_POD_SECONDS` seconds
- **THEN** the row patches nothing

#### Scenario: An alternatives Workflow whose pods the API refuses to list
- **WHEN** the list of the pods of a running alternatives Workflow fails and the round runs
- **THEN** the round raises no error and the row patches nothing
