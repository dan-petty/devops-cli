# Spec Delta

## ADDED Requirements

### Requirement: The implement WorkflowTemplate deletes each step pod when the step completes

WorkflowTemplate `roadmap-implement` (`k8s/devops/workflowtemplate-roadmap-implement.yaml`) SHALL set `spec.podGC.strategy` to `OnPodCompletion`, so Argo deletes each step pod when the step completes. It SHALL set `spec.podGC.deleteDelayDuration` to `10m`, so the pod of a failed step stays for the report of the item and stays not ready below the 15 minutes of the hold of `KubePodNotReady`.

#### Scenario: The pod GC strategy of the implement WorkflowTemplate
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-implement") | .spec.podGC.strategy'` runs
- **THEN** it prints `OnPodCompletion`

#### Scenario: The delay of the pod deletion
- **WHEN** `uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "WorkflowTemplate" and .metadata.name == "roadmap-implement") | .spec.podGC.deleteDelayDuration'` runs
- **THEN** it prints `10m`

#### Scenario: The template still passes the validators
- **WHEN** `uv run pre-commit run argo-lint --hook-stage manual --all-files` and `uv run devops k8s lint k8s/devops` run
- **THEN** both pass

### Requirement: Pending an agent after the release

An agent SHALL run a live read after the release to confirm that no roadmap job pod in namespace `devops` stays in phase `Pending` or `Failed` for more than 15 minutes.

#### Scenario: Post-release pod read
- **WHEN** an agent runs `kubectl -n devops get pods -o wide` after the release that deploys the change, earliest at the release time and latest 7 days after it
- **THEN** the output lists no roadmap job pod in phase `Pending` or `Failed` with an `AGE` above 15 minutes, and the agent posts the result in one comment on the item
