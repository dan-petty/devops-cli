# roadmap-service-workflows Specification

## Purpose

What the roadmap Service may do with Argo Workflows in namespace devops: the Role verbs, the admission policy that limits the spec of each Workflow it makes, and the semaphore keys of the lanes in ConfigMap roadmap-limits.

## Requirements

### Requirement: The Service role may make and delete Workflows
Role `roadmap-service-jobs` SHALL allow `create`, `delete`, `get` and `list` on `workflows` of the API group `argoproj.io`, and MUST NOT allow `patch` or `update` on `workflows` or any verb on `workflowtemplates`.

#### Scenario: The four verbs and no more
- **WHEN** after the release, `kubectl auth can-i <verb> workflows.argoproj.io -n devops --as=system:serviceaccount:devops:roadmap-service` runs for each verb
- **THEN** it prints `yes` for `create`, `get`, `list` and `delete`, and `no` for `patch`

### Requirement: An admission policy limits the Workflows of the Service
ValidatingAdmissionPolicy `roadmap-service-workflows` SHALL admit a `CREATE` of a Workflow by the Service account only when its `spec` holds a `workflowTemplateRef` with only a `name` that starts with `roadmap-`, and optionally `arguments`, and no other key.

#### Scenario: A template of the roadmap
- **WHEN** after the release, a server dry run as the Service account creates a Workflow whose `spec` holds only `workflowTemplateRef: {name: roadmap-resolve}`
- **THEN** the create succeeds

#### Scenario: A refused spec
- **WHEN** a server dry run as the Service account creates a Workflow with `templates`, with the name `devops-cli-noop`, or with `serviceAccountName: default`
- **THEN** the create fails and the message names `roadmap-service-workflows`

### Requirement: The limits ConfigMap holds the four lanes
ConfigMap `roadmap-limits` SHALL hold `agent` 2, `research` 1, `steward` 1 and `triage` 1.

#### Scenario: The four keys
- **WHEN** after the release, `kubectl get configmap roadmap-limits -n devops -o jsonpath='{.data}'` runs
- **THEN** it shows `agent` 2, `research` 1, `steward` 1 and `triage` 1
