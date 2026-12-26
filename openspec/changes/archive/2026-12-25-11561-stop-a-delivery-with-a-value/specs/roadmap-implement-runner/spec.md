## ADDED Requirements

### Requirement: The implement prompt forbids unmeasured values
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL tell the agent to write no measured value, date or command output that no command of the run printed and that the task text does not give. It SHALL tell the agent to write only values that its commands printed or that the task text gives.

#### Scenario: A task asks for a live value
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_implement.md`
- **THEN** the prompt forbids a measured value, date or command output that no command of the run printed and that the task text does not give

### Requirement: The implement prompt stops when a task needs an unreachable service
The implement prompt `src/devops_cli/ai/tasks/roadmap_implement.md` SHALL tell the agent to leave the task box empty, not archive the change, and name the command and its error in the last message when a task needs a service that the pod cannot reach.

#### Scenario: A task needs a service outside the pod
- **WHEN** a test reads `src/devops_cli/ai/tasks/roadmap_implement.md`
- **THEN** the prompt tells the agent to leave the task box empty, not archive the change, and name the command and its error in the last message when a task needs a service that the pod cannot reach

### Requirement: A regression test holds the implement prompt rules
`tests/roadmap/phases/test_roadmap_implement_prompt.py` SHALL hold a regression test for each new rule of the implement prompt. Each test SHALL fail and name the missing rule when that rule leaves the prompt.

#### Scenario: A required rule is removed from the implement prompt
- **WHEN** a developer removes one of the new rules from `src/devops_cli/ai/tasks/roadmap_implement.md` and runs `uv run pytest -n 4 tests/roadmap/phases/test_roadmap_implement_prompt.py`
- **THEN** a test fails and names the missing rule
