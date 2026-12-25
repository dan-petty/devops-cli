# roadmap-refine-pods Delta

## MODIFIED Requirements

### Requirement: Refine WorkflowTemplate defines mutex, semaphore, deadline, retention and retry
WorkflowTemplate `roadmap-refine` in `k8s/devops/workflowtemplate-roadmap-refine.yaml` SHALL set `activeDeadlineSeconds: 3600`, the item mutex `refine-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`, the ConfigMap semaphore key `refine` of `roadmap-limits` and `podGC.strategy: OnWorkflowSuccess`. It SHALL set `ttlStrategy.secondsAfterSuccess: 600` and `ttlStrategy.secondsAfterFailure: 691200`, and a retry that applies only to exit code 75.

#### Scenario: Built WorkflowTemplate fields
- **WHEN** the refine row creates the Workflow of an item from the template
- **THEN** the Workflow waits for a place of the key `refine`, and its container runs `devops roadmap refine --repo <repo> --job-item <item> --confirm`

#### Scenario: Manifest checks
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** both commands exit 0 with the template in the tree

## ADDED Requirements

### Requirement: The refine container has literal sizes that fit a node
The container of `roadmap-refine` SHALL set its CPU and memory requests and limits as literal values in the manifest, so the memory-fit check reads them from the template. Its memory request and its memory limit SHALL be no larger than the allocatable memory of the smallest node. A spec SHALL NOT repeat these sizes.

#### Scenario: The memory-fit check
- **WHEN** an agent runs `uv run pytest tests/k8s/test_roadmap_refine_template.py`
- **THEN** the command exits 0

## REMOVED Requirements

### Requirement: The refine container requests 200m CPU and 768Mi memory
**Reason**: The sizes belong in the manifest, and the template has other values.
**Migration**: Read "The refine container has literal sizes that fit a node".
