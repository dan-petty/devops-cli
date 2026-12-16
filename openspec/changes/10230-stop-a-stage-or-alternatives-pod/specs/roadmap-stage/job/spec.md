# Spec Delta

## ADDED Requirements

### Requirement: The stage row stops a stage Workflow whose pod stays Pending or Unknown

The row `stage` SHALL stop a stage Workflow of its repository whose pod is in phase `Pending` or `Unknown` and was created `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` seconds or more before the round: it SHALL call the one watch `stop_pending_pod` of `implement_deadline.py`, patch `spec.shutdown` to `Terminate`, set `roadmap.devops-cli/pod-pending` to the age in seconds, and log the Workflow, the phase and the seconds. It SHALL patch no other stage Workflow.

#### Scenario: One watch for the 3 rows
- **WHEN** a test reads `stop_pending_pod` of `devops_cli.roadmap.stage.stage_submit` and of `devops_cli.roadmap.alternatives_submit`
- **THEN** both are the function `stop_pending_pod` of `devops_cli.roadmap.implement.implement_deadline`, the function that `manage_deadlines` of the `implement` row also calls, and the `stage` row reads no pod of its own

#### Scenario: A stage pod at the pending time
- **WHEN** the `stage` row of the repository lists a running stage Workflow with a pod in phase `Pending` created `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` seconds before the round, and the list of its pods succeeds
- **THEN** the row patches `spec.shutdown` to `Terminate` on that Workflow, sets the annotation `roadmap.devops-cli/pod-pending` to `900`, and logs the Workflow, the phase `Pending` and `900`

#### Scenario: A stage pod before the pending time
- **WHEN** the pod was created `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` seconds less 1 before the round
- **THEN** the row patches nothing

#### Scenario: A stage pod in unknown phase
- **WHEN** the pod is in phase `Unknown` and was created `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` seconds before the round
- **THEN** the row patches `spec.shutdown` to `Terminate` and sets the annotation `roadmap.devops-cli/pod-pending`

#### Scenario: A stage pod that ended
- **WHEN** the stage Workflow has no pod in phase `Pending` or `Unknown` and one pod in phase `Succeeded`
- **THEN** the row patches nothing

#### Scenario: A stage Workflow that already has the annotation
- **WHEN** the stage Workflow has the annotation `roadmap.devops-cli/pod-pending` and its pod is still in phase `Pending` after its creation by `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` seconds
- **THEN** the row patches nothing

#### Scenario: A stage Workflow of another repository
- **WHEN** the list holds a running stage Workflow with no owner and repository label of the repository, and its pod is in phase `Pending` after its creation by `CONST_ROADMAP_STAGE_PENDING_POD_SECONDS` seconds
- **THEN** the row patches nothing

#### Scenario: A stage Workflow whose pods the API refuses to list
- **WHEN** the list of the pods of a running stage Workflow fails and the round runs
- **THEN** the round raises no error and the row patches nothing

### Requirement: The pod-pending stop of the stage and alternatives pods is checked after the release

An agent SHALL run the Prometheus query of issue #10230 no earlier than 1 day after the release that holds this change and no later than 14 days after it, and SHALL confirm that no new `devops-cli-stage-*` or `devops-cli-alternatives-*` pod stays `Pending` for 15 minutes after the release.

#### Scenario: The alert history after the release
- **WHEN** an agent runs `uv run devops prometheus query 'count by (pod) (count_over_time(ALERTS{alertname="KubePodNotReady",alertstate="firing",namespace="devops",pod=~"devops-cli-(stage|alternatives)-.*"}[14d]))'` 1 day or more after the release and 14 days or less after it
- **THEN** the query lists no pod that stayed in phase `Pending` for 15 minutes after the release, and a listed pod whose phase was no `Pending` is named with that phase
