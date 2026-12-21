# Spec Delta

## MODIFIED Requirements

### Requirement: The no-op template mounts no token
WorkflowTemplate `devops-cli-noop` in namespace `devops` MUST set `automountServiceAccountToken: false` and `executor.serviceAccountName: argo-executor` in its spec. It MUST hold the mutex `item-{{workflow.parameters.repo}}-shard-{{=asInt(workflow.parameters.item) % 16}}` in the list `spec.synchronization.mutexes`, and it MUST be a resource of `k8s/devops/kustomization.yaml`.

#### Scenario: Rendered no-op template
- **WHEN** a person renders `k8s/devops` with `kubectl kustomize`
- **THEN** the render holds WorkflowTemplate `devops-cli-noop` with `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor` and the sharded item mutex, and `argo lint --offline` accepts it

#### Scenario: Pending a person after the merge
- **WHEN** Argo CD syncs Application `devops`, and an agent runs the measurement of `k8s/README.md` with `repo=<owner>.<name>` casefolded
- **THEN** the Measurement section of `k8s/README.md` records the run date and controller version, the Workflow names and times, the 401 or 403 answer of the API server to the main container, if the mutex wait counts toward the deadline, if the wait keeps its place across a controller restart, and the template parameter behavior under `templateReferencing: Strict`

## ADDED Requirements

### Requirement: Shard the item mutex names of roadmap WorkflowTemplates
Every WorkflowTemplate in `k8s/devops` whose mutex name holds the item number SHALL use one of 16 shard names for each repository and row, `<row>-<lock>-shard-<k>` or `item-<repo>-shard-<k>`, where `<k>` is the item number modulo 16. The mutexes `intake-<repo>` and `task-<repo>` SHALL stay per-repository because they hold no item. The controller lock set SHALL stay bounded over 7 days with the same work.

#### Scenario: Template schema and lint checks
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files` run on the five changed WorkflowTemplates
- **THEN** both commands exit 0 and report no schema or lint error for those templates

#### Scenario: Bounded lock names after the release
- **WHEN** between 7 and 14 days after the release an agent runs `kubectl get workflowtemplate -n devops -o yaml` and `uv run devops prometheus query 'count by (lock_name) (argo_workflows_locks_taken_total)'`
- **THEN** each `synchronization.mutexes` entry of the five templates uses the sharded expression, and each `lock_name` label is a shard 0 to 15 of one of those rows and repositories, with no item number

#### Scenario: Flat working set over 7 days
- **WHEN** on each of 7 days after the release an agent runs `uv run devops prometheus query 'max_over_time(container_memory_working_set_bytes{container="controller",namespace="argo-workflows"}[7d])'` and `uv run devops prometheus query 'count(argo_workflows_locks_taken_total)'`
- **THEN** the working set stays flat at its first-day plateau, and the lock-name count does not grow with the items that the Service works
