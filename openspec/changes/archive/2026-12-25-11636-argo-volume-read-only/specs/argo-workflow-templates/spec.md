## ADDED Requirements

### Requirement: An init container beside a model phase has the Argo volume read only
A WorkflowTemplate of `k8s/devops` that runs a model phase in an init container SHALL set a `podSpecPatch` that mounts the volume `var-run-argo` at `/var/run/argo` with `readOnly: true` in each init container that the template declares. A model phase is an init container that reads `DEVOPS_CLI_AI_API_KEY` and has no `restartPolicy: Always`.

#### Scenario: Each template of the folder
- **WHEN** `tests/k8s/test_argo_volume_read_only.py` reads each `workflowtemplate-*.yaml` of `k8s/devops`
- **THEN** it finds a model phase in an init container of `roadmap-alternatives` and of `roadmap-resolve`, and each init container of these templates has the patch

#### Scenario: A template with no patch for one container
- **WHEN** the test reads a copy of `roadmap-alternatives` with no patch, and a copy whose patch keeps write access for `agent`
- **THEN** it names `prepare` and `agent` for the first copy, and `agent` for the second

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads a pod of the next Workflow of `roadmap-alternatives` and of `roadmap-resolve` after the release
- **THEN** each init container of the template has `readOnly: true` for `/var/run/argo`, and the Workflow ends Succeeded
