# Delta Specification: k8s-planner-run-job

## MODIFIED Requirements

### Requirement: A suspended CronJob holds the planner run pod
The devops stack SHALL hold the suspended CronJob `devops-cli-scan-run` (ADR 0076) with the pod of the review scan Job.

#### Scenario: The CronJob is read from the stack
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/`
- **THEN** CronJob `devops-cli-scan-run` sets `suspend: true`, `backoffLimit: 0`, `restartPolicy: Never`, `activeDeadlineSeconds: 120`, `ttlSecondsAfterFinished`, `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB=true`, and `OTEL_SERVICE_NAME=roadmap-scan-run`

### Requirement: The Role allows get on the CronJob
Role `roadmap-service-jobs` SHALL allow `get` on CronJob `devops-cli-scan-run`.

#### Scenario: The rules of the Role
- **WHEN** a person runs `kubectl auth can-i get cronjob/devops-cli-scan-run -n devops --as=system:serviceaccount:devops:roadmap-service`
- **THEN** the API server answers `yes`

### Requirement: The admission policy admits the planner shape
The ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL admit the review scan Job that `PLANNER_TEMPLATE` renders, SHALL refuse a scan Job that reads a Secret or breaks an isolation control, and SHALL refuse `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB` on every non-scan Job or WorkflowTemplate.

#### Scenario: The Job of the template passes
- **WHEN** `tests/roadmap/test_roadmap_run_job.py` evaluates `roadmap-service-jobs` against a scan Job, a scan Job reading a Secret, and a runner Job setting `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB`
- **THEN** the valid scan Job passes with no refusal and both violating Jobs are refused

### Requirement: The kustomization and deploy-stack hold the new files
The kustomization of the roadmap Service and `k8s/devops/` SHALL list `cronjob-scan-run.yaml`, `networkpolicy-scan-run.yaml`, `workflowtemplate-review-data.yaml`, and `cronworkflow-review-data.yaml`.

#### Scenario: A read of the kustomization
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run argo-lint --hook-stage manual --all-files` renders `k8s/devops`
- **THEN** the render holds CronJob `devops-cli-scan-run`, NetworkPolicy `devops-cli-scan-run`, and WorkflowTemplate and CronWorkflow `review-data`

## ADDED Requirements

### Requirement: Daily review-data workflow populates offline scanner caches
WorkflowTemplate and daily CronWorkflow `review-data` SHALL run `devops review fetch-databases` and `devops review rules fetch` with the runner image, namespace egress, and no Secret, writing caches into claim `roadmap-service-home`.

#### Scenario: Argo lint accepts review-data manifests
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files` validates `k8s/devops/`
- **THEN** `workflowtemplate-review-data.yaml` and `cronworkflow-review-data.yaml` pass with no Secret reference

### Requirement: Direct review executor is restricted to scan Jobs
`review_tool_executor` SHALL return `DirectToolExecutor` only when `roadmap.review.in_scan_job` is true. A review in a runner pod SHALL start no scanner and list each scanner as not run.

#### Scenario: Scan Job uses direct executor and runner pod runs no scanner
- **WHEN** `tests/ai/review/test_review_runner_executor.py` runs reviews with `in_scan_job=True` and `in_runner=True`
- **THEN** `in_scan_job=True` uses `DirectToolExecutor` and `in_runner=True` starts zero scanners

### Requirement: Review step launches one scan Job per judged head and judges findings
The `review` step SHALL launch one scan Job per judged head, wait with no verdict while it runs, return `needs fix` on any admitted `high` or `critical` finding on a changed line, and list other admitted findings in the COMMENT review.

#### Scenario: Review step starts scan Job, waits, and enforces high/critical findings
- **WHEN** `tests/roadmap/steps/test_roadmap_step_review.py` runs `run_review` with a running and then completed scan Job
- **THEN** a running scan Job yields `WAIT` with no verdict and a completed scan Job with a `HIGH` changed-line finding yields `NEEDS_FIX`
