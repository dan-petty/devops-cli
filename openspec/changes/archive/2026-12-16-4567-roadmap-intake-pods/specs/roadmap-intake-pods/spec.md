# roadmap-intake-pods Specification

## Purpose

Run batch intake and scoped intake as units of their own: one Argo Workflow of WorkflowTemplate `roadmap-intake` for each issue that a webhook delivery names, and one for each batch pass that the sweep finds due (#4567, ADR 0049, ADR 0052).

## ADDED Requirements

### Requirement: Intake WorkflowTemplate defines mutex, semaphore, deadline, and command
WorkflowTemplate `roadmap-intake` in `k8s/devops/workflowtemplate-roadmap-intake.yaml` SHALL set `activeDeadlineSeconds: 900`, a container `command` that starts with `devops`, the per-repository mutex `intake-{{workflow.parameters.repo}}`, the ConfigMap semaphore key `triage` of `roadmap-limits`, and `ttlStrategy.secondsAfterSuccess: 600`. It SHALL pass `kubeconform` and `argo-lint`.

#### Scenario: Built WorkflowTemplate fields
- **WHEN** the manifest is validated with `uv run pre-commit run kubeconform --hook-stage manual --all-files`, `uv run pre-commit run argo-lint --hook-stage manual --all-files` and `uv run pre-commit run kube-linter --hook-stage manual --all-files`
- **THEN** each hook passes, and after the release `kubectl get workflowtemplate roadmap-intake -n devops -o yaml` shows the deadline, the command, the mutex, the semaphore key and the TTL

### Requirement: The intake unit runs in one container
Each container of `roadmap-intake` SHALL hold the model key and the GitHub App key, because no model call of the step has a shell or a tool (ADR 0061). A model call that gets a shell or a tool SHALL move the step to the phases `prepare`, `agent` and `publish`.

#### Scenario: A step with no shell
- **WHEN** `rg -n "tools=|toolsets=|capabilities=" src/devops_cli/roadmap/intake/ src/devops_cli/roadmap/steps/intake.py src/devops_cli/roadmap/steps/premise.py` runs
- **THEN** it finds no match, so the unit keeps one container

### Requirement: The template picks the scoped or the batch pass with a quoted item parameter
The entry template SHALL run `intake-scoped` when the `item` parameter is not empty, and `intake-batch` when it is empty. Each `when` expression SHALL quote the parameter, so an empty value stays a valid expression. Only `intake-scoped` SHALL pass `--item`.

#### Scenario: Conditions of the two steps
- **WHEN** a batch unit and a scoped unit of `roadmap-intake` have run after the release
- **THEN** `kubectl get workflow <unit> -n devops -o jsonpath='{.status.nodes}'` shows the node `intake-batch` for the batch unit and the node `intake-scoped` for the scoped unit, and the other node is skipped

### Requirement: Launcher passes casefolded repository parameters and deterministic unit names
The `roadmap-intake` launcher SHALL pass `repo` as casefolded `<owner>.<name>` and `repo_path` as casefolded `<owner>/<name>`. It SHALL build the same name for the same repository and issue, so a repeated create gets HTTP 409.

#### Scenario: Mixed-case repository submitted twice
- **WHEN** `submit_scoped_intake` builds and creates the unit for `Example-Org/Example-Repo` issue 1234 twice
- **THEN** the Workflow parameters hold `repo=example-org.example-repo` and `repo_path=example-org/example-repo`, the two names match, and the second create recovers from HTTP 409 as `existed`

### Requirement: Intake step runs batch and scoped triage without a clone or refine mark
`devops roadmap step intake --repo <owner/name> [--item <n>]` SHALL run intake with no git clone and write one JSON result line. It SHALL exit 0 when it is done or has nothing to do, 75 when a transient error stops it, and 1 for another error. It SHALL pass `DEFAULT_ROADMAP_INTAKE_LIMIT` in batch mode. In scoped mode it SHALL write no last success and SHALL keep every other entry of the intake record. It SHALL write no `refine_due` stamp and no due key.

#### Scenario: Batch P0 placement and scoped record preservation
- **WHEN** `run_intake_step` places a P0 fix in batch mode and then runs scoped mode for a second issue
- **THEN** batch mode passes `DEFAULT_ROADMAP_INTAKE_LIMIT`, writes no `refine_due` stamp, `due_jobs` includes `Job.REFINE`, and scoped mode keeps the earlier entry of the record and writes no `schedule.json`

#### Scenario: Exit codes of the command
- **WHEN** `devops roadmap step intake` runs with a rate limit error, with another typed error, and with no valid repository
- **THEN** it exits 75, 1 and 1, and a normal run exits 0 with one result line

### Requirement: The scoped intake pass decides its one issue
`run_intake_step` with `item_number` SHALL decide and write nothing for another issue.

#### Scenario: A pass about one of three candidates
- **WHEN** `run_intake_step` runs with `item_number` 2 for candidate 2 of three candidates
- **THEN** the model judges candidate 2 alone, and only candidate 2 gets labels

#### Scenario: A pass about an issue that is already an Item
- **WHEN** `run_intake_step` runs with `item_number` for an issue that holds a `priority/*` label, and no other candidate is open
- **THEN** the model judges nothing, the store records no write, and no intake record is written

### Requirement: Router creates the unit and records the delivery only after a create
For an `issues` `opened`, `edited` or `reopened` delivery of a managed repository that names an issue, the router SHALL create the `roadmap-intake` Workflow of that issue in a worker thread and SHALL write no intake due key. It SHALL record the delivery id only after the create succeeds or gets HTTP 409.

#### Scenario: Create, repeated delivery and 409 conflict
- **WHEN** signed `issues` `opened` deliveries arrive on a normal create, on a repeated delivery id, and on a new delivery id for the same issue
- **THEN** the normal create and the conflict record the delivery id, the repeated id creates no second unit, no intake due key is written, and the create runs on a thread other than the event loop

### Requirement: Router makes no unit and records nothing during a hold or after a failed create
During the maintenance pause (the key `roadmap:pause`), the router SHALL create no unit and answer 200 `paused`. After a failed create, it SHALL answer 500. Neither SHALL record a delivery id or write a mark. The router thread runs in no Service poll round, so the pause SHALL be read from the key itself.

#### Scenario: Pause and failed create
- **WHEN** a signed `issues` `opened` delivery arrives during the pause, and another arrives while the create fails with HTTP 503
- **THEN** the pause creates no unit and answers 200 `paused`, the failure answers 500, and neither records its delivery id

### Requirement: Sweep submits batch intake only when due and deletes an ended unit
The intake row of the Service poll SHALL run no intake selection and take no `model_call_slot`. It SHALL submit a batch `roadmap-intake` Workflow only when `_intake_due` returns true, and it SHALL delete an ended unit of the same name before the create, so a unit that reached its deadline runs again. The round SHALL NOT run the row while the failure ledger suspends it.

#### Scenario: Not-due poll and deadline-failed unit recovery
- **WHEN** `_intake_due` returns false, and later a failed batch unit exists and `_intake_due` returns true
- **THEN** the not-due poll creates no Workflow, and the next poll deletes the failed unit and creates a new batch unit

### Requirement: The Service holds no intake lane and keeps the shared scoped queue
`SCOPED_UPDATES` SHALL hold no row of the job `intake`, and `service_lanes()` SHALL hold no lane named `intake`. `ServiceManager.enqueue_scoped` and `RepoWorker._pending_scoped` SHALL stay for the other scoped updates until #4568 and #4574 retire them.

#### Scenario: Lanes and queue after the change
- **WHEN** a test reads `SCOPED_UPDATES`, `service_lanes()` and a `RepoWorker`
- **THEN** no scoped update has the job `intake`, no lane is named `intake`, the row `intake` runs in the lane `retitle`, and the worker holds `_pending_scoped`
