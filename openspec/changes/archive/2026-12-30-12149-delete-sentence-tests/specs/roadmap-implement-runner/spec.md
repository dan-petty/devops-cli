# Spec Delta

## REMOVED Requirements

### Requirement: A regression test holds the implement prompt rules
**Reason**: The requirement asks for a test of the sentences of a prompt that no program reads. Such a test fails when a person writes the rule in other words, and it does not show that the agent obeys the rule.
**Migration**: None. The requirements `The implement prompt forbids unmeasured values` and `The implement prompt stops when a task needs an unreachable service` hold the two rules.

## MODIFIED Requirements

### Requirement: The implement prompt forbids unmeasured values
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL tell the agent to write no measured value, date or command output that no command of the run printed and that the task text does not give. It SHALL NOT forbid a value that the agent decides, such as a constant.

#### Scenario: A task asks for a live value
- **WHEN** a task asks for a measured value that no command of the run printed and that the task text does not give
- **THEN** the agent writes no such value

### Requirement: The implement prompt stops when a task needs an unreachable service
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL tell the agent to leave the task box empty, not archive the change, and name the command and its error in the last message when a task needs a service that the pod cannot reach.

#### Scenario: A task needs a service outside the pod
- **WHEN** a task needs a service that the pod cannot reach
- **THEN** the agent leaves the task box empty, does not archive the change, and names the command and its error in its last message
