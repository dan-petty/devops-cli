# k8s-planner-run-job Specification

## Purpose
The manifest, the NetworkPolicy, the Role row, the `review-data` workflow, and the admission rules of the review scan Job (ADR 0076, #8730): offline static scanners in a pod with no credential, no token, no network, read-only checkout and data mounts, and two small writable scratch volumes.

## Requirements

### Requirement: A suspended CronJob holds the planner run pod
The devops stack SHALL hold the suspended CronJob `devops-cli-scan-run` (ADR 0076) with the pod of the review scan Job.

#### Scenario: The CronJob is read from the stack
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/`
- **THEN** CronJob `devops-cli-scan-run` sets `suspend: true`, `backoffLimit: 0`, `restartPolicy: Never`, `activeDeadlineSeconds: 120`, `ttlSecondsAfterFinished`, `DEVOPS_CLI_ROADMAP_REVIEW_IN_SCAN_JOB=true`, and `OTEL_SERVICE_NAME=roadmap-scan-run`

### Requirement: The pod holds two writable volumes and two read-only ones
The pod SHALL mount `emptyDir` `home` at `/home/devops` and `emptyDir` `tmp` at `/tmp`, each with a size limit. It SHALL mount projected ConfigMaps `devops-cli-config-sandbox` and `devops-cli-config-overrides` at `/config` read only and claim `roadmap-service-home` at `/repo` read only, and it SHALL hold no other volume.

#### Scenario: A writable path outside the two volumes
- **WHEN** a Job of the template adds an `emptyDir` volume, renames `sources[1]`, or sets `readOnly: false` on the claim
- **THEN** the admission policy refuses the Job

### Requirement: The pod holds no credential and no token
The pod SHALL set `automountServiceAccountToken: false`, and its container SHALL hold no `envFrom` and no `valueFrom`.

#### Scenario: A Secret in envFrom
- **WHEN** a Job of the template sets `envFrom` with Secret `devops-cli`
- **THEN** the admission policy refuses the Job

### Requirement: The pod runs as UID 1000 with no privilege
The pod SHALL set `runAsNonRoot: true`, `runAsUser: 1000`, `runAsGroup: 1000` and `seccompProfile: RuntimeDefault`, and the container SHALL set `allowPrivilegeEscalation: false`, `readOnlyRootFilesystem: true` and drop every capability.

#### Scenario: The security context of the pod and of the container
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/`
- **THEN** the CronJob pod and container hold each non-root, read-only, seccomp, and capability-drop field

### Requirement: The run Job caps CPU and memory
The container SHALL request and limit 1 CPU and 2Gi of memory, and the Job SHALL set a deadline of 120 seconds.

#### Scenario: The resources and the deadline
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/`
- **THEN** both the request and limit are 1 CPU and 2Gi and the deadline is 120 seconds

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

### Requirement: deploy-stack renders the credential-free sandbox ConfigMap
On a native cluster without Argo CD, `devops k8s deploy-stack --stack devops` SHALL render and apply ConfigMap `devops-cli-config-sandbox` from the active config after applying `k8s/devops/` manifests and `devops-cli-config`; on an Argo CD cluster, it SHALL skip imperative ConfigMap writes so Argo CD manages checked-in ConfigMaps via GitOps.

#### Scenario: Deploy the devops stack on a native cluster
- **WHEN** deploy-stack runs for the devops stack on a native cluster
- **THEN** the command applies checked-in manifests first and then sends `devops-cli-config` and `devops-cli-config-sandbox` on stdin

#### Scenario: Deploy the devops stack on an Argo CD-managed cluster
- **WHEN** deploy-stack runs for the devops stack on a cluster that Argo CD manages
- **THEN** the command skips imperative ConfigMap writes and lets Argo CD sync checked-in `devops-cli-config*`

### Requirement: The sandbox ConfigMap drops every credential key at any depth
The rendered `devops-cli-config-sandbox` SHALL omit every key of its `devops-cli.yaml` value whose lower-case name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS` and whose value is not a number or a boolean, at any depth of maps and lists, and SHALL keep every other key with its value.

#### Scenario: Credential keys at the top level and nested
- **WHEN** the template config holds github_token, api_key, db_password and a secret key beside non-credential keys
- **THEN** the rendered devops-cli.yaml value holds none of those four keys and still holds the non-credential keys with their values

### Requirement: The sandbox ConfigMap keeps a number under a credential-like name
The rendered `devops-cli-config-sandbox` MUST keep a key whose name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS` when its value is a number or a boolean, because a number or a boolean is no credential: each credential of the settings is text.

#### Scenario: Token budgets of a template
- **WHEN** the sandbox ConfigMap is rendered from a template that holds `roadmap.stage.limit` and `roadmap.review.token_budget` as numbers
- **THEN** the rendered devops-cli.yaml value holds the two keys with their template values

### Requirement: The sandbox ConfigMap keeps the name and the data key the run Job mounts
The rendered ConfigMap MUST keep the name `devops-cli-config-sandbox` and the single data key `devops-cli.yaml`, so the planner run Job mounts it at `/config` with `DEVOPS_CLI_CONFIG` unchanged.

#### Scenario: Name and data key are stable
- **WHEN** the sandbox ConfigMap is rendered from any config
- **THEN** metadata.name is devops-cli-config-sandbox and data holds exactly the key devops-cli.yaml

### Requirement: teardown-stack deletes the sandbox ConfigMap
The command `devops k8s teardown-stack --stack devops` SHALL delete ConfigMap `devops-cli-config-sandbox` with `--ignore-not-found`, as it deletes `devops-cli-config`.

#### Scenario: Tear down the devops stack
- **WHEN** the teardown runs for the devops stack
- **THEN** the command issues kubectl delete configmap devops-cli-config-sandbox -n devops --ignore-not-found and exits 0 when the ConfigMap is absent

### Requirement: A dry run names the sandbox ConfigMap and prints no value of it
The commands `devops k8s deploy-stack --stack devops --dry-run` and `devops k8s teardown-stack --stack devops --dry-run` SHALL name the sandbox ConfigMap with the other rendered resources and SHALL print no value of it.

#### Scenario: Dry run of the devops stack
- **WHEN** the command runs with --dry-run for the devops stack
- **THEN** the details name devops/devops-cli-config-sandbox and hold none of its content

### Requirement: A test names each credential key of the rendered config
A test SHALL parse the rendered ConfigMap, walk every key of the `devops-cli.yaml` value at any depth, and name each key whose lower-case name holds a word of `CONST_MCP_SECRET_PARAMETER_WORDS` and whose value is not a number or a boolean.

#### Scenario: The walk names a credential key
- **WHEN** the walk runs on a hand-built config that holds github_token at the top level and ai.api_key nested
- **THEN** it names github_token and ai.api_key

#### Scenario: The rendered ConfigMap holds no credential key
- **WHEN** the walk runs on devops-cli-config-sandbox rendered from a template that holds a credential key at the top level and one nested
- **THEN** it names no key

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
