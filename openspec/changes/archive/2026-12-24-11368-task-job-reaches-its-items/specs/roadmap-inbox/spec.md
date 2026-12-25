## ADDED Requirements

### Requirement: The inbox lists each task item that the task job takes no more
`devops roadmap inbox` SHALL list one line of the class `task` for each open, free New task item that a run left open on the same text, or that the task job filed, and for each task item whose dependencies lead back to it. The line SHALL name only the ways on that work for that case.

#### Scenario: A task that a run left open
- **WHEN** a run ended on a New task item and its text did not change
- **THEN** the output lists one line for it in the class `task`

#### Scenario: Two tasks that wait for each other
- **WHEN** the bodies of two task items each name the other item as a dependency
- **THEN** the output lists one line for each, with the path of the cycle

#### Scenario: A due task
- **WHEN** a New task item had no run
- **THEN** the output lists no line of the class `task` for it
