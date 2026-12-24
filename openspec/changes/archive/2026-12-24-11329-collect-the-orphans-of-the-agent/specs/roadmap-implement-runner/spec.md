## ADDED Requirements

### Requirement: The implement agent collects orphans in an Argo step
The container of the template `agent` of WorkflowTemplate `roadmap-implement` SHALL start `devops` under `tini -s`, because PID 1 of an Argo step is `argoexec`, which collects at most one ended process each second.

#### Scenario: A command of the agent leaves many orphans
- **WHEN** the commands of the agent leave more than one orphan each second, and the orphans end
- **THEN** `tini` collects each orphan, and the task count of the pod does not grow with the count of the orphans

#### Scenario: The template loses the subreaper
- **WHEN** the command of the container is not `tini -s -- devops`
- **THEN** a manifest test fails
