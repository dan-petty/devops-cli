# roadmap-service-workflows Specification

## Purpose

What the roadmap Service may do with Argo Workflows in namespace devops: the Role verbs, the admission policy that limits the spec of each Workflow it makes, and the semaphore keys of the lanes in ConfigMap roadmap-limits.

## Requirements

### Requirement: An admission policy limits the Workflows of the Service
ValidatingAdmissionPolicy `roadmap-service-workflows` SHALL admit a `CREATE` of a Workflow by the Service account only when its `spec` holds a `workflowTemplateRef` with only a `name` that starts with `roadmap-`, and optionally `arguments`, and no other key.

#### Scenario: A template of the roadmap
- **WHEN** after the release, a server dry run as the Service account creates a Workflow whose `spec` holds only `workflowTemplateRef: {name: roadmap-resolve}`
- **THEN** the create succeeds

#### Scenario: A refused spec
- **WHEN** a server dry run as the Service account creates a Workflow with `templates`, with the name `devops-cli-noop`, or with `serviceAccountName: default`
- **THEN** the create fails and the message names `roadmap-service-workflows`

### Requirement: The Service role may make, patch and delete Workflows
Role `roadmap-service-jobs` SHALL allow `create`, `delete`, `get`, `list` and `patch` on `workflows` of the API group `argoproj.io`, and MUST NOT allow `update` on `workflows` or any verb on `workflowtemplates`.

#### Scenario: The five verbs and no more
- **WHEN** after the release, `kubectl auth can-i <verb> workflows.argoproj.io -n devops --as=system:serviceaccount:devops:roadmap-service` runs for each verb
- **THEN** it prints `yes` for `create`, `get`, `list`, `delete` and `patch`, and `no` for `update`

### Requirement: An UPDATE of the Service changes only the deadline, the shutdown and the annotations of the code
ValidatingAdmissionPolicy `roadmap-service-workflows` SHALL admit an `UPDATE` of a Workflow by the Service account only when it changes nothing but `spec.activeDeadlineSeconds` (1 to 14400), `spec.shutdown` (`Terminate`) and the annotations that the constants `CONST_ROADMAP_IMPLEMENT_ANNOTATION_*` name. A test SHALL compare the names in the policy with these constants and fail when they are different.

#### Scenario: The names of the policy and of the code
- **WHEN** the test `test_the_workflow_policy_names_each_annotation_that_the_deadline_code_writes` in `tests/k8s/test_k8s_cluster_job.py` reads the policy
- **THEN** the two lists of the rule and its message hold the names of the constants, and no other name

#### Scenario: The patch that ends an unschedulable Workflow
- **WHEN** the policy evaluates an `UPDATE` that sets `spec.shutdown: Terminate` and the annotations `roadmap.devops-cli/stalled` and `roadmap.devops-cli/unschedulable`
- **THEN** the policy admits it

#### Scenario: Another annotation
- **WHEN** the policy evaluates an `UPDATE` that changes the annotation `roadmap.devops-cli/branch`
- **THEN** the policy refuses it

### Requirement: The limits ConfigMap holds the slots of each lane
ConfigMap `roadmap-limits` SHALL hold `agent` 1, `implement` 2, `refine` 2, `research` 1, `steward` 1, `task` 1 and `triage` 1. WorkflowTemplate `roadmap-stage` SHALL take the semaphore key `agent`, and WorkflowTemplate `roadmap-implement` SHALL take the key `implement`. A WorkflowTemplate SHALL take at most one semaphore key, because Argo stops each other Workflow that needs one of the keys of a Workflow that waits for two.

#### Scenario: The keys after the release
- **WHEN** after the release, `kubectl get configmap roadmap-limits -n devops -o jsonpath='{.data}'` runs
- **THEN** it shows `agent` 1, `implement` 2, `refine` 2, `research` 1, `steward` 1, `task` 1 and `triage` 1

#### Scenario: The implement and the stage lanes are apart
- **WHEN** the test `test_the_implement_and_the_stage_workflows_queue_in_lanes_of_two_and_one` in `tests/k8s/test_k8s_cluster_job.py` reads the templates and the ConfigMap
- **THEN** `roadmap-implement` takes only `implement`, `roadmap-stage` takes only `agent`, the key `implement` is 2, the key `agent` is 1, and each key of the ConfigMap has a template that takes it

#### Scenario: Two implement Workflows run at the same time
- **WHEN** after the release, an implement Workflow of one repository runs, the Service creates one of another repository, and a node has room
- **THEN** both Workflows have a running pod at the same time

#### Scenario: A third implement Workflow waits with no pod
- **WHEN** after the release, two implement Workflows run and the Service creates a third one
- **THEN** the third Workflow is `Pending` with no pod until one of the first two ends, and a stage Workflow can start in that time
