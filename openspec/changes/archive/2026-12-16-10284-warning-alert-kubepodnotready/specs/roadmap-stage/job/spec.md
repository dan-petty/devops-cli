## MODIFIED Requirements

### Requirement: The stage WorkflowTemplate is the template of a stage unit
The manifests SHALL hold `WorkflowTemplate` `roadmap-stage` in namespace `devops` (`k8s/devops/workflowtemplate-stage.yaml`). Its init container `prepare` and its `containerSet` containers `agent` and `main` (`--phase publish`) run `ghcr.io/dan-petty/devops-cli/runner` with `main` depending on `agent`, ServiceAccount `devops-cli`, executor `argo-executor`, mutex `item-{{workflow.parameters.lock}}-{{workflow.parameters.item}}`, semaphore `agent`, and `retryStrategy` on exit code 75.

#### Scenario: Validate the stage WorkflowTemplate
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run on the changed `k8s/devops/workflowtemplate-stage.yaml`
- **THEN** both commands exit 0 and validate the template with the init container `prepare` and the `containerSet`, with `main` depending on `agent`

#### Scenario: The rendered WorkflowTemplate
- **WHEN** `kustomize`, `argo-lint`, `kubeconform`, and `kube-linter` render and validate `k8s/devops`
- **THEN** `WorkflowTemplate` `roadmap-stage` passes all checks, keeps the App key and cache/state passwords in `prepare` and `main` (`--phase publish`) only, keeps the model key in `agent` only, binds `--repo` and `DEVOPS_CLI_SERVICE_GITHUB_APP_TOKEN_REPOSITORY` to `{{workflow.parameters.repo}}`, sets `DEVOPS_CLI_ROADMAP_STATE_USER=sweep` on `prepare` and `main` (`--phase publish`) only, and sets `PYTEST_XDIST_AUTO_NUM_WORKERS` on `agent` to its CPU limit

#### Scenario: The digest of the runner image
- **WHEN** `kubectl kustomize` renders a kustomization over `k8s/devops` with an image override for `ghcr.io/dan-petty/devops-cli/runner`
- **THEN** each container of `WorkflowTemplate` `roadmap-stage` names that tag and digest

## ADDED Requirements

### Requirement: The agent of the stage pod cannot replace the state folder
`publish` mounts the state volume in the run folder that `agent` writes, while `agent` runs. `agent` SHALL mount its own empty volume read only at `/run/roadmap/state` and SHALL NOT mount the volume `state`. ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL refuse a `roadmap-*` WorkflowTemplate that breaks this rule, also through `containerSet.volumeMounts`, which Argo appends to each container.

#### Scenario: An agent container without the read-only mount
- **WHEN** `tests/k8s/test_devops_jobs_llm_key.py::test_admission_policy_refuses_a_container_set_agent_that_can_replace_the_state_folder` evaluates the policy on the stage template and on copies in which the mount of `agent` is missing, is writable or is of the volume `state`, or in which the `containerSet.volumeMounts` name the volume `state`
- **THEN** the policy admits the stage template and refuses each copy

### Requirement: A main container that never ran its command gives no exit code
`ClusterJobs.list_workflows` SHALL give a Workflow no exit code when a `Container` node of its last pod, other than `main`, did not succeed. Argo then records an exit code of its executor for `main`, and the Service SHALL read that end as it reads a failed init container, such as `evicted` for a disruption.

#### Scenario: A disruption during agent
- **WHEN** `test_a_container_set_main_that_never_ran_its_command_gives_no_exit_code` lists a Workflow whose `agent` node failed and whose `main` pod exit code is 143
- **THEN** the Workflow has no exit code, and the exit code of `main` stays when `agent` succeeded

### Requirement: Pending an agent after the release
After the release (earliest start: the merge and the Argo CD sync of Application `devops`; latest start: 30 days after the merge), an agent MUST read Prometheus to verify that `KubePodNotReady` does not fire for a stage pod that runs for more than 15 minutes.

#### Scenario: Post-release agent live proof
- **WHEN** Application `devops` has synced the merged change, and a stage unit has run for more than 15 minutes
- **THEN** An agent runs `uv run devops prometheus query-range 'ALERTS{alertname="KubePodNotReady",namespace="devops",pod=~"devops-cli-stage-.*"}' --start <time of the Argo CD sync> --step 60s` and the command returns no series, so no stage pod stayed in `Pending`, `Unknown` or `Failed` for 15 minutes
