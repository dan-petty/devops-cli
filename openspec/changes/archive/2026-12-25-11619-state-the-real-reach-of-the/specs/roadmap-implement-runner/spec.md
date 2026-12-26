# Spec Delta

## MODIFIED Requirements

### Requirement: The implement prompt forbids unmeasured values
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL tell the agent to write no measured value, date or command output that no command of the run printed and that the task text does not give. It SHALL NOT forbid a value that the agent decides, such as a constant.

#### Scenario: A task asks for a live value
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_implement.md`
- **THEN** the prompt forbids a measured value, date or command output that no command of the run printed and that the task text does not give
