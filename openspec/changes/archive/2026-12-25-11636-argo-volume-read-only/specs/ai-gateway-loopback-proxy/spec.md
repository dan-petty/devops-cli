## ADDED Requirements

### Requirement: The Service reads the unit log, not the log of Argo

For the pod of a Workflow, `log_tail` with no container name and `pod_end` SHALL leave out the containers that Argo adds: `init` and `wait`, and `supervisor` in the init-less pod layout.

#### Scenario: Each layout of Argo

- **WHEN** a unit pod has a running container `wait` or `supervisor` before a running container `main`, and `log_tail` reads the Workflow with no container name
- **THEN** it returns the log of `main`

#### Scenario: The container of Argo ends with a failure status

- **WHEN** `main` ended with exit status 75 and `wait` or `supervisor` ended with exit status 1
- **THEN** `pod_end` gives exit status 75
