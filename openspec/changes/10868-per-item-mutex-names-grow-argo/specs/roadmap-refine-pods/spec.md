# Spec Delta

## MODIFIED Requirements

### Requirement: Refine WorkflowTemplate defines mutex, semaphore, deadline, retention and retry
WorkflowTemplate `roadmap-refine` in `k8s/devops/workflowtemplate-roadmap-refine.yaml` SHALL set `activeDeadlineSeconds: 3600`, the item mutex `refine-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`, the ConfigMap semaphore key `agent` of `roadmap-limits` and `podGC.strategy: OnWorkflowSuccess`. It SHALL set `ttlStrategy.secondsAfterSuccess: 3600` and `ttlStrategy.secondsAfterFailure: 691200`, and a retry that applies only to exit code 75.

#### Scenario: Built WorkflowTemplate fields
- **WHEN** a test reads `k8s/devops/workflowtemplate-roadmap-refine.yaml`
- **THEN** the template holds those fields and values, and the container runs `devops roadmap refine --repo <repo> --job-item <item> --confirm`

#### Scenario: Manifest checks
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** both commands exit 0 with the template in the tree
