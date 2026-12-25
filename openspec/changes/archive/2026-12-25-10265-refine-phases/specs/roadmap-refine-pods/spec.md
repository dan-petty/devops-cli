## MODIFIED Requirements

### Requirement: Refine WorkflowTemplate defines mutex, semaphore, deadline, retention and retry
WorkflowTemplate `roadmap-refine` in `k8s/devops/workflowtemplate-roadmap-refine.yaml` SHALL set `activeDeadlineSeconds: 3600`, the item mutex `refine-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`, the ConfigMap semaphore key `refine` of `roadmap-limits` and `podGC.strategy: OnWorkflowSuccess`. It SHALL set `ttlStrategy.secondsAfterSuccess: 600` and `ttlStrategy.secondsAfterFailure: 691200`, and a retry that applies only to exit code 75.

#### Scenario: Built WorkflowTemplate fields
- **WHEN** the refine row creates the Workflow of an item from the template
- **THEN** the Workflow waits for a place of the key `refine`, and each of its containers runs `devops roadmap refine --repo <repo> --job-item <item> --confirm --phase <phase> --work /run/roadmap` with its phase

#### Scenario: Manifest checks
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** both commands exit 0 with the template in the tree

### Requirement: The refine pod holds only the keys of its job
The containers `agent` and `judge` of `roadmap-refine` SHALL read one Secret key, the model key from Secret `devops-jobs-llm-key`. The containers of `prepare`, `read` and `publish` SHALL read the App key and the Valkey passwords of the user `sweep` from their Secrets, and SHALL NOT read the model key. The pod SHALL mount no ServiceAccount token.

#### Scenario: Keys of the template
- **WHEN** a test reads the environment of each container
- **THEN** each Secret reference is one of those of its phase, and `automountServiceAccountToken` is false

### Requirement: The refine container has literal sizes that fit a node
Each container of `roadmap-refine` SHALL set its CPU and memory requests and limits as literal values in the manifest, so the memory-fit check reads them from the template. The memory request of the pod is the larger of its largest init container and the sum of its `containerSet`. This request and the sum of the memory limits of the `containerSet` SHALL be no larger than the allocatable memory of the smallest node. A spec SHALL NOT repeat these sizes.

#### Scenario: The memory-fit check
- **WHEN** an agent runs `uv run pytest tests/k8s/test_roadmap_refine_template.py`
- **THEN** the command exits 0

## ADDED Requirements

### Requirement: The refine pod runs its phases one after the other
The pod of `roadmap-refine` SHALL run `prepare`, `agent` and `read` as init containers, then `judge` and `main` in a `containerSet`, where `main` runs `publish` and depends on `judge`. `judge` SHALL mount an empty volume of its own read only at `/run/roadmap/state`. `publish` SHALL mount each folder of the run read only.

#### Scenario: Containers and volumes of the template
- **WHEN** a test reads the template
- **THEN** the containers have that order, only the phases with the App key mount the volume `state`, and `agent`, `judge` and `publish` mount the clone read only

#### Scenario: A judge container that could replace the state folder
- **WHEN** the policy `roadmap-service-jobs` reads the template with no mount of `judge` at `/run/roadmap/state`, with a writable one, or with the volume `state` there
- **THEN** it refuses the template

### Requirement: The refine pod runs again when any phase with the App key exits 75
The retry expression of `roadmap-refine` SHALL read the exit code of `main` and the message of the node, because Argo gives the exit code of an init container only in that message.

#### Scenario: Expression of the retry
- **WHEN** `tests/k8s/test_retry_init_container.py` reads the template
- **THEN** the expression names `lastRetry.exitCode`, `lastRetry.message` and `exit code 75`

## REMOVED Requirements

### Requirement: Pending a person after the merge
**Reason**: The person merged the change of #4568, and the unit has its phases now.
**Migration**: None.
