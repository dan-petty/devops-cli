# Spec Delta

## ADDED Requirements

### Requirement: Each retry template waits between its tries
Each template in `k8s/devops` that sets `retryStrategy` SHALL set `retryStrategy.backoff` with `duration: 30s` and `factor: "2"`, and SHALL keep its `limit` and `expression`. The 16 templates of 15 WorkflowTemplates that lacked `backoff` SHALL each get it.

#### Scenario: The render holds a backoff on every retry template
- **WHEN** `kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .spec.templates[]? | select(.retryStrategy and (.retryStrategy.backoff == null))] | length == 0'` runs
- **THEN** the command prints `true` and exits 0, and `kubectl kustomize k8s/devops | yq -o=json '.' | jq -r 'select(.kind == "WorkflowTemplate") | .metadata.name as $n | .spec.templates[]? | select(.retryStrategy and (.retryStrategy.backoff == null)) | "\($n)/\(.name)"'` prints no line

#### Scenario: Each backoff uses the stages of the existing templates
- **WHEN** `kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .spec.templates[]? | select(.retryStrategy and ((.retryStrategy.backoff.duration // "") != "30s" or (.retryStrategy.backoff.factor // "") != "2"))] | length == 0'` runs
- **THEN** the command prints `true` and exits 0

### Requirement: The waits fit the deadline and the start interval
The total retry wait of each template (210 s for `limit: "3"`, 90 s for `limit: "2"`) MUST stay below its WorkflowTemplate `activeDeadlineSeconds`. The start interval of its CronWorkflow or Service row MUST be at least that wait, or the starter MUST start no run while the earlier run is active: the CronWorkflow sets `concurrencyPolicy: Forbid`, or the submitter refuses a new Workflow while one runs.

#### Scenario: The waits fit each deadline
- **WHEN** `kubectl kustomize k8s/devops | yq -o=json '.' | jq -s -e '[.[] | select(.kind == "WorkflowTemplate") | .metadata.name as $n | .spec as $s | .spec.templates[]? | select(.retryStrategy) | select((.retryStrategy.limit|tonumber) > 3 or $s.activeDeadlineSeconds <= 210)] | length == 0'` runs
- **THEN** the command prints `true` and exits 0, and the smallest `activeDeadlineSeconds` of a retry template is 600 s

#### Scenario: The waits fit each start interval or the starter forbids overlap
- **WHEN** the CronWorkflow schedules and `concurrencyPolicy` of `k8s/devops/cronworkflow-*.yaml`, the Service row intervals of `k8s/devops/configmap.yaml` and `src/devops_cli/roadmap/run.py`, and the `task` row guard of `src/devops_cli/roadmap/task_submit.py` are read beside `uv run devops k8s lint k8s/devops`
- **THEN** the lint exits 0 with no finding, every CronWorkflow sets `concurrencyPolicy: Forbid`, the smallest start interval of the 16 changed templates is 300 s from `cronworkflow-roadmap-sweep.yaml`, the `task` row starts at that sweep cadence and starts no second Workflow while one runs, and `rag-ingest` (180 s interval) starts no run while its 210 s of waits runs

### Requirement: The changed manifests pass kubeconform and the k8s lint
Each changed WorkflowTemplate MUST pass the `kubeconform` hook and the lint of `uv run devops k8s lint k8s/devops` with no failed file, and `argo lint --offline` MUST accept each Argo object of `k8s/devops`.

#### Scenario: The kubeconform hook accepts the rendered base
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` runs
- **THEN** the hook exits 0 and reports no failed file

#### Scenario: The stack lint accepts k8s/devops
- **WHEN** `uv run devops k8s lint k8s/devops` runs
- **THEN** the command exits 0 with no finding

#### Scenario: Argo lint accepts the templates
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files` runs
- **THEN** the hook exits 0 and reports no lint error

### Requirement: Pending an agent after the rollout of the retry backoff
After the pull request merges and Argo CD syncs `k8s/devops`, an agent SHALL read the live WorkflowTemplates and SHALL post the output in one comment on #12066.

#### Scenario: The agent reads the live WorkflowTemplates
- **WHEN** an agent runs `kubectl -n devops get workflowtemplate -o json | jq -r '.items[] | .metadata.name as $n | .spec.templates[] | select(.retryStrategy and (.retryStrategy.backoff | not)) | "\($n)/\(.name)"'` at earliest 1 hour and at latest 7 days after the merge
- **THEN** the command prints no line, and the agent posts the output in one comment on #12066
