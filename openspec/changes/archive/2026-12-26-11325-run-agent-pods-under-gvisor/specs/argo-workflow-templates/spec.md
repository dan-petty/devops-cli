# argo-workflow-templates Specification

## ADDED Requirements

### Requirement: The agent pods of the roadmap run in the gVisor sandbox
The template of WorkflowTemplates `roadmap-implement` and `roadmap-stage` that runs the phase `agent` SHALL set `runtimeClassName: gvisor` in its `podSpecPatch`, and SHALL start the container of that phase with `tini -s -- devops`. The template `prepare` of `roadmap-implement` SHALL select the nodes of that RuntimeClass, because the claim `run` binds to its node.

#### Scenario: The committed templates
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops` and lints it
- **THEN** the check `agent-pod-sandbox` gives no finding

#### Scenario: A template loses a part of the sandbox
- **WHEN** the render of one of the two templates has no line `runtimeClassName: gvisor`, starts the agent with no `tini -s`, has no container of the phase `agent`, or has no node selector on `prepare`
- **THEN** the check `agent-pod-sandbox` names the template

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads `uname -r` in the container `main` of the `agent` pod of `roadmap-implement` and in the container `agent` of the pod of `roadmap-stage`
- **THEN** both kernel versions end with `-gvisor`

### Requirement: An Argo step under gVisor shares the volume of the executor
Each template of a WorkflowTemplate whose pod runs under RuntimeClass `gvisor` SHALL set the annotations `dev.gvisor.spec.mount.var-run-argo.share: pod`, `dev.gvisor.spec.mount.var-run-argo.type: bind` and `dev.gvisor.spec.mount.var-run-argo.options: rw`. Without them, the Argo executor gets no file event at the end of a container.

#### Scenario: A template under the class has no annotation
- **WHEN** the `podSpecPatch` of a template or of its WorkflowTemplate names the class, and one of the three annotations is missing or has another value
- **THEN** the check `gvisor-argo-volume` names the WorkflowTemplate

#### Scenario: Pending an agent after the release
- **WHEN** the container `main` of a step under the class ends with exit code 0
- **THEN** the step has the phase Succeeded 10 s later at most
