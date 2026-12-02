# argo-workflow-templates Specification

## Purpose

The WorkflowTemplates of the product base `k8s/devops` run the roadmap jobs as Argo Workflows in namespace `devops`. This capability keeps each template on the release digest, and gives the no-op template of the roadmap Workflows its identity and its item mutex.

## Requirements

### Requirement: The release digest reaches each template image
The kustomization `k8s/devops/kustomization.yaml` MUST name the field `spec/templates[]/container/image` of kind `WorkflowTemplate` in a `configurations` entry. So the `images` entry of Application `devops` sets the release digest of each container template of a WorkflowTemplate, as it does for a CronJob or a Deployment.

#### Scenario: Rendered template image digest
- **WHEN** a person renders `k8s/devops` with `kubectl kustomize` with an `images` entry that sets the release digest of the service image and of the runner image
- **THEN** the image of each container template of WorkflowTemplates `devops-cli-noop`, `rag-ingest` and `infra-drift` ends with the release digest, and its pull policy is `IfNotPresent`

### Requirement: The no-op template mounts no token
WorkflowTemplate `devops-cli-noop` in namespace `devops` MUST set `automountServiceAccountToken: false` and `executor.serviceAccountName: argo-executor` in its spec. It MUST hold the mutex `item-{{workflow.parameters.repo}}-{{workflow.parameters.item}}` in the list `spec.synchronization.mutexes`, and it MUST be a resource of `k8s/devops/kustomization.yaml`.

#### Scenario: Rendered no-op template
- **WHEN** a person renders `k8s/devops` with `kubectl kustomize`
- **THEN** the render holds WorkflowTemplate `devops-cli-noop` with `automountServiceAccountToken: false`, `executor.serviceAccountName: argo-executor` and the item mutex, and `argo lint --offline` accepts it

#### Scenario: Pending a person after the merge
- **WHEN** Argo CD syncs Application `devops`, and a person submits `devops-cli-noop` once and then two Workflows of one item with a `hold` on the first
- **THEN** a comment on #4566 gives the Workflow names and times, the 401 or 403 answer of the API server to the main container, if the mutex wait counts toward the deadline, if the wait keeps its place across a controller restart, and the template spec that a queued Workflow starts
