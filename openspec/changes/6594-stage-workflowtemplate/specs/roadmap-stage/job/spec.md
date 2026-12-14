## ADDED Requirements

### Requirement: The stage WorkflowTemplate is the template of a stage unit
The manifests SHALL hold `WorkflowTemplate` `roadmap-stage` in namespace `devops` (`k8s/devops/workflowtemplate-stage.yaml`). Its init containers `prepare` and `agent` and main container `publish` run `ghcr.io/dan-petty/devops-cli/runner` with ServiceAccount `devops-cli`, executor `argo-executor`, mutex `item-{{workflow.parameters.lock}}-{{workflow.parameters.item}}`, semaphore `agent`, and `retryStrategy` on exit code 75.

#### Scenario: The rendered WorkflowTemplate
- **WHEN** `kustomize`, `argo-lint`, `kubeconform`, and `kube-linter` render and validate `k8s/devops`
- **THEN** `WorkflowTemplate` `roadmap-stage` passes all checks, keeps the App key and cache/state passwords in `prepare` and `publish` only, keeps the model key in `agent` only, binds `--repo` and `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` to `{{workflow.parameters.repo}}`, sets `DEVOPS_CLI_ROADMAP_STATE_USER=sweep` on `prepare` and `publish` only, and sets `PYTEST_XDIST_AUTO_NUM_WORKERS` on `agent` to its CPU limit

#### Scenario: The digest of the runner image
- **WHEN** `kubectl kustomize` renders a kustomization over `k8s/devops` with an image override for `ghcr.io/dan-petty/devops-cli/runner`
- **THEN** each container of `WorkflowTemplate` `roadmap-stage` names that tag and digest

### Requirement: Stage units run as Workflows rather than batch Jobs
The policy `roadmap-service-jobs` SHALL hold no stage Job rules and SHALL refuse any batch Job created by the Service whose pod template carries `app.kubernetes.io/component: roadmap-stage`. The Service SHALL submit and delete stage units through `workflows` (`argoproj.io`) referencing `WorkflowTemplate` `roadmap-stage` under policy `roadmap-service-workflows`.

#### Scenario: A batch Job with component roadmap-stage is refused
- **WHEN** the policy `roadmap-service-jobs` evaluates a batch Job created by `system:serviceaccount:devops:roadmap-service` with label `app.kubernetes.io/component: roadmap-stage`
- **THEN** the policy refuses the Job

#### Scenario: Stage unit cleanup uses Workflows
- **WHEN** the Service cleans up an ended stage unit before a re-submit or recovery
- **THEN** it deletes the Workflow through `ClusterJobs.delete_workflow` and treats 404 as already deleted

### Requirement: The stage WorkflowTemplate bounds its agent test workers
The `agent` container of `WorkflowTemplate` `roadmap-stage` SHALL set `PYTEST_XDIST_AUTO_NUM_WORKERS` to the number of its CPU limit so `pytest-xdist` does not start a worker per host CPU.

#### Scenario: A stage agent starts no worker for each CPU of the node
- **WHEN** the stage agent runs `pytest` in a pod with a CPU limit of 1 on a node with 48 CPUs
- **THEN** `pytest-xdist` starts 1 worker

## REMOVED Requirements

### Requirement: The stage CronJob is the template of a stage Job
**Reason**: Replaced by `WorkflowTemplate` `roadmap-stage` in `k8s/devops/workflowtemplate-stage.yaml` (#6594).
**Migration**: Submit stage units as Argo Workflows referencing `WorkflowTemplate` `roadmap-stage`.

### Requirement: The admission policy admits a stage Job of the Service with its own rules
**Reason**: Stage units are submitted as Argo Workflows under `roadmap-service-workflows` rather than batch Jobs under `roadmap-service-jobs` (#6594).
**Migration**: `roadmap-service-jobs` refuses `app.kubernetes.io/component: roadmap-stage` on any batch Job.

### Requirement: The Service deletes a stage Job and no other Job
**Reason**: Stage units are Argo Workflows deleted via `ClusterJobs.delete_workflow`; `roadmap-service-job-deletes` admits only suspended fix-checks Jobs (#6594).
**Migration**: Delete stage units through `workflows` (`argoproj.io`).

### Requirement: The stage agent bounds its test workers
**Reason**: Replaced by `The stage WorkflowTemplate bounds its agent test workers` because `WorkflowTemplate` `roadmap-stage` fixes the `agent` container env without a batch Job policy rule (#6594).
**Migration**: `WorkflowTemplate` `roadmap-stage` pins `PYTEST_XDIST_AUTO_NUM_WORKERS` on `agent`.

### Requirement: The stage rule admits the roadmap state user of the template
**Reason**: Stage units are Argo Workflows whose container environment is fixed by `WorkflowTemplate` `roadmap-stage` rather than submitted as mutable Job PodSpecs (#6594).
**Migration**: `WorkflowTemplate` `roadmap-stage` pins `DEVOPS_CLI_ROADMAP_STATE_USER=sweep` on `prepare` and `publish` only.

### Requirement: The stage rule pins every token repository entry
**Reason**: Stage units are Argo Workflows whose container environment is fixed by `WorkflowTemplate` `roadmap-stage` (#6594).
**Migration**: `WorkflowTemplate` `roadmap-stage` binds both `--repo` and `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` to `{{workflow.parameters.repo}}`.
