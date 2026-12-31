# argo-workflow-templates

## MODIFIED Requirements

### Requirement: The patch of an Argo pod under gVisor has one fixed form
Each `podSpecPatch` that applies to a template under RuntimeClass `gvisor`, and that sets the class or names containers, SHALL have one fixed form: the class, then at most `dnsPolicy: None` with a `dnsConfig` that holds only `nameservers`, then only the container `supervisor` with its `resources`. So a patch cannot add a container without limits or take a limit away.

#### Scenario: The patch gives `supervisor` no limit
- **WHEN** the `podSpecPatch` that sets the class gives `supervisor` no CPU limit, no memory limit or a limit of 0
- **THEN** the check `gvisor-pod-limits` names the WorkflowTemplate

#### Scenario: A patch has another form
- **WHEN** a `podSpecPatch` of the template or of the spec puts `limits` on another level, adds a container or changes the limits of another container
- **THEN** the check `gvisor-pod-limits` names the WorkflowTemplate
