## ADDED Requirements

### Requirement: Each container of an Argo pod under gVisor has limits
Each template of a WorkflowTemplate whose pod runs under RuntimeClass `gvisor` SHALL give a CPU limit and a memory limit above 0 to each of its containers, init containers and sidecars, and to the container `supervisor` of Argo in its `podSpecPatch`. Without one of them, the kubelet sets no limit for the pod, and no limit of a container holds.

#### Scenario: The committed templates
- **WHEN** `uv run pre-commit run kube-linter --hook-stage manual --all-files` renders `k8s/devops` and lints it
- **THEN** the check `gvisor-pod-limits` gives no finding

#### Scenario: A container has no limit
- **WHEN** the render of a template under the class has a container, an init container or a sidecar with no CPU limit, with no memory limit or with a limit of 0
- **THEN** the check `gvisor-pod-limits` names the WorkflowTemplate

#### Scenario: Pending an agent after the release
- **WHEN** an agent reads the metrics of the kubelet for the pod of a stage unit and for the pod `agent` of an implement unit
- **THEN** each pod has a CPU quota and a memory limit, and both units end Succeeded

### Requirement: The patch of an Argo pod under gVisor has one fixed form
Each `podSpecPatch` that applies to a template under RuntimeClass `gvisor`, and that sets the class or names containers, SHALL have one fixed form: the class, then only the container `supervisor` with its `resources`. So a patch cannot add a container without limits or take a limit away.

#### Scenario: The patch gives `supervisor` no limit
- **WHEN** the `podSpecPatch` that sets the class gives `supervisor` no CPU limit, no memory limit or a limit of 0
- **THEN** the check `gvisor-pod-limits` names the WorkflowTemplate

#### Scenario: A patch has another form
- **WHEN** a `podSpecPatch` of the template or of the spec puts `limits` on another level, adds a container or changes the limits of another container
- **THEN** the check `gvisor-pod-limits` names the WorkflowTemplate
