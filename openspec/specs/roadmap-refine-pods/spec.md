# roadmap-refine-pods Specification

## Purpose

Run each refine item as a unit of its own: one Argo Workflow of WorkflowTemplate `roadmap-refine` for each item that the refine selection takes, created by the refine row, so a Service rollout stops no model round (#4568, ADR 0049, ADR 0052).

## Requirements

### Requirement: Refine WorkflowTemplate defines mutex, semaphore, deadline, retention and retry
WorkflowTemplate `roadmap-refine` in `k8s/devops/workflowtemplate-roadmap-refine.yaml` SHALL set `activeDeadlineSeconds: 3600`, the item mutex `refine-{{workflow.parameters.lock}}-shard-{{=asInt(workflow.parameters.item) % 16}}`, the ConfigMap semaphore key `refine` of `roadmap-limits` and `podGC.strategy: OnWorkflowSuccess`. It SHALL set `ttlStrategy.secondsAfterSuccess: 600` and `ttlStrategy.secondsAfterFailure: 691200`, and a retry that applies only to exit code 75.

#### Scenario: Built WorkflowTemplate fields
- **WHEN** the refine row creates the Workflow of an item from the template
- **THEN** the Workflow waits for a place of the key `refine`, and each of its containers runs `devops roadmap refine --repo <repo> --job-item <item> --confirm --phase <phase> --work /run/roadmap` with its phase

#### Scenario: Manifest checks
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files` and `uv run pre-commit run argo-lint --hook-stage manual --all-files`
- **THEN** both commands exit 0 with the template in the tree

### Requirement: The refine pod holds the labels of its job
The pod of `roadmap-refine` SHALL carry the labels `app.kubernetes.io/name: devops-cli-job`, `app.kubernetes.io/component: roadmap-refine`, `valkey-client: "true"` and `browser-client: "true"`. The template SHALL be listed in `k8s/devops/kustomization.yaml`.

#### Scenario: Labels of the template
- **WHEN** a test reads the template and the kustomization
- **THEN** the pod labels are as stated, and the kustomization lists the file

### Requirement: The refine pod holds only the keys of its job
The containers `agent` and `judge` of `roadmap-refine` SHALL read one Secret key, the model key from Secret `devops-jobs-llm-key`. The containers of `prepare`, `read` and `publish` SHALL read the App key and the Valkey passwords of the user `sweep` from their Secrets, and SHALL NOT read the model key. The pod SHALL mount no ServiceAccount token.

#### Scenario: Keys of the template
- **WHEN** a test reads the environment of each container
- **THEN** each Secret reference is one of those of its phase, and `automountServiceAccountToken` is false

### Requirement: The refine pod reaches SearXNG
NetworkPolicy `searxng-refine-clients` SHALL select the pods with `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-refine`, and SHALL give them one egress rule to namespace `research` on TCP 8080.

#### Scenario: Rendered policy
- **WHEN** a test reads `k8s/devops/networkpolicy-research.yaml`
- **THEN** the policy `searxng-refine-clients` selects those two labels and has one egress rule to namespace `research` on TCP 8080

### Requirement: The refine row submits one unit for each selected item and does not wait
The refine row of the Service SHALL read the selection of a refine round, write what the selection owes the items that wait, and create one `roadmap-refine` Workflow for each selected item. It SHALL make no model call, SHALL NOT wait for a unit, and SHALL create no unit while the maintenance pause holds. The Workflow SHALL carry no owner reference, and its `spec` SHALL hold only `workflowTemplateRef` and `arguments`.

#### Scenario: Two selected items
- **WHEN** the refine row runs with two items that the selection takes and no live unit
- **THEN** the fake cluster records one create for each item, no model call happens, no wait call happens, and no create body holds `ownerReferences`

#### Scenario: Maintenance pause
- **WHEN** the refine row runs while the maintenance pause holds
- **THEN** the fake cluster records no create

### Requirement: A unit name comes from the repository, the item and the text of a person
The name of a refine unit SHALL come from the repository, the row, the item and the hash of the body outside the blocks of refine and of the alternatives check. A create that gets HTTP 409 SHALL count as an existing unit. The row SHALL delete an ended unit of the same name before it creates a new one, and SHALL delete no unit that runs.

#### Scenario: Same body, ended unit and edited body
- **WHEN** the row creates the unit of item 42 twice for one body, then finds an ended unit of that name, then runs after a body edit
- **THEN** the second create reports an existing unit, the ended unit is deleted before the new create, and the edited body gives a different name

### Requirement: Refine job-item refines one item when the rules of a round take it
`devops roadmap refine --job-item <n>` SHALL run the rules of a refine round for item `n` alone, and SHALL refine the item only when they take it. When they make the item wait, the command SHALL refine nothing, SHALL write what the selection owes that item, and SHALL exit 0. The option SHALL exclude `--item`. The command SHALL exit 0 when it is done, 1 for a typed stop and 75 when a coordination key does not answer.

#### Scenario: A taken item and a waiting item
- **WHEN** `devops roadmap refine --job-item 42` runs with open New items 42 and 43, and then runs for an item whose rules make it wait
- **THEN** only item 42 reaches a model call in the first run, the second run makes no model call and exits 0, and a run with `--item` and `--job-item` together exits 1

#### Scenario: Exit codes
- **WHEN** the command runs with a typed stop of the round, and with a Valkey that does not answer
- **THEN** it exits 1 and 75

### Requirement: The refine pod writes as the App and counts its requests
A pod run of `--job-item` SHALL ask for a token with the permissions of `ServiceRow.REFINE` only, SHALL count its GitHub requests in the shared request windows, SHALL write through `RefineWriter` with the edit checks `_body_unchanged_since_read` and `_whole_body_unchanged_since_read`, and SHALL write one `job=refine` result line with `tokens` and `cost_usd_micros` to stderr.

#### Scenario: Result line and permissions
- **WHEN** `devops roadmap refine --job-item 42 --confirm` refines item 42 with one model call
- **THEN** stderr holds one `job=refine` result line with `tokens` and `cost_usd_micros`, and the token request holds the permissions of `ServiceRow.REFINE`

#### Scenario: A body that changed during the round
- **WHEN** the body of item 42 changes between the read and the write of the unit
- **THEN** the unit writes nothing for item 42, and the next round reads the item again

### Requirement: Refine writes no stage due mark
`JobOutcome` SHALL hold no field that says that refine set an item Ready, and no code SHALL write `stage_due` to `schedule.json`. The stage row SHALL find a Ready item by its label.

#### Scenario: The refine row and stage in one round
- **WHEN** a round runs the rows `refine` and `stage` with both due
- **THEN** stage runs before refine and `schedule.json` holds no `stage_due` entry

### Requirement: Pending an agent after the release
After the release, an agent SHALL confirm that the next due refine items each run in a Workflow of `roadmap-refine` that ends Succeeded, and 7 days later SHALL confirm that no refine Workflow ended Failed or Error because its pod was deleted.

#### Scenario: Live run and 7-day count
- **WHEN** an agent with a second-agent review runs `kubectl get workflows -n devops -l app.kubernetes.io/component=roadmap-refine` after the first due unit ends and before `secondsAfterSuccess` deletes it, and again 7 days after the release
- **THEN** each unit ended Succeeded, one comment on #4568 gives the Workflow names and the result lines, and the 7-day count of killed units is 0

### Requirement: The commands of the refine template refine the item
The commands that the containers of WorkflowTemplate `roadmap-refine` run SHALL call the model for an item that the rules of a round take, and SHALL write the result to the item. A test SHALL read these commands from the manifest.

#### Scenario: Commands of the template on a due item
- **WHEN** a test runs each `devops` command of the template, in order, for one New item that a round would take, with a model that gives a Ready proposal
- **THEN** each command exits 0, the model gets one proposal call, and the item is Ready with a refine section

### Requirement: The refine container has literal sizes that fit a node
Each container of `roadmap-refine` SHALL set its CPU and memory requests and limits as literal values in the manifest, so the memory-fit check reads them from the template. One container runs at a time, so the largest memory limit SHALL be no larger than the allocatable memory of the smallest node. A spec SHALL NOT repeat these sizes.

#### Scenario: The memory-fit check
- **WHEN** an agent runs `uv run pytest tests/k8s/test_roadmap_refine_template.py`
- **THEN** the command exits 0

### Requirement: The refine pod runs its phases one after the other
The pod of `roadmap-refine` SHALL run `prepare`, `agent`, `read` and `judge` as init containers in this order, and `publish` in the container of the template. No container with the model key SHALL run at the same time as a container with the App key. `publish` SHALL mount each folder of the run read only. Each init container SHALL mount the Argo volume `/var/run/argo` read only.

#### Scenario: Containers and volumes of the template
- **WHEN** a test reads the template
- **THEN** the containers have that order with no sidecar and no `containerSet`, only the phases with the App key mount the volume `state`, `agent`, `judge` and `publish` mount the clone read only, and `podSpecPatch` sets `readOnly: true` for the Argo volume of each init container

### Requirement: The refine pod runs again when any phase with the App key exits 75
The retry expression of `roadmap-refine` SHALL read the exit code of the container `main`, which runs `publish`, and the message of the node, because Argo gives the exit code of an init container only in that message.

#### Scenario: Expression of the retry
- **WHEN** `tests/k8s/test_retry_init_container.py` reads the template
- **THEN** the expression names `lastRetry.exitCode`, `lastRetry.message` and `exit code 75`

### Requirement: One unit holds its proposal runs in one Workflow and one slot
The row `refine` SHALL submit the same Workflow for each value of `roadmap.refine.branch_runs`. In the manifests of this repository, the slots of the lane `refine` times the value of `roadmap.refine.branch_runs` SHALL be 2 or less.

#### Scenario: Two runs in the ConfigMap
- **WHEN** a change sets `roadmap.refine.branch_runs` to 2 in `k8s/devops/configmap.yaml` and leaves `refine: "2"` in `k8s/devops/configmap-roadmap-limits.yaml`
- **THEN** `tests/k8s/test_roadmap_refine_template.py` fails and names the slots and the runs
