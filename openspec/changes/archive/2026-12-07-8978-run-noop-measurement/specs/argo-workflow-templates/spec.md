# argo-workflow-templates Specification Delta

## MODIFIED Requirements

### Requirement: The no-op template mounts no token
WorkflowTemplate `devops-cli-noop` in namespace `devops` MUST set `automountServiceAccountToken: false` and `executor.serviceAccountName: argo-executor` in its spec. It MUST hold the mutex `item-{{workflow.parameters.repo}}-{{workflow.parameters.item}}` in the list `spec.synchronization.mutexes`, and it MUST be a resource of `k8s/devops/kustomization.yaml`.

#### Scenario: Rendered no-op template
- **WHEN** a person renders `k8s/devops` with `kubectl kustomize`
- **THEN** the render holds WorkflowTemplate `devops-cli-noop` with `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor` and the item mutex, and `argo lint --offline` accepts it

#### Scenario: Pending a person after the merge
- **WHEN** Argo CD syncs Application `devops`, and an agent runs the measurement of `k8s/README.md` with `repo=<owner>.<name>` casefolded
- **THEN** the Measurement section of `k8s/README.md` records the run date and controller version, the Workflow names and times, the 401 or 403 answer of the API server to the main container, if the mutex wait counts toward the deadline, if the wait keeps its place across a controller restart, and the template parameter behavior under `templateReferencing: Strict`
