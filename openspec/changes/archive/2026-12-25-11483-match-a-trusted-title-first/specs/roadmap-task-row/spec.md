## MODIFIED Requirements

### Requirement: A task waits for the issue that it depends on
The due check SHALL leave out an item that depends on an open issue, also when intake did not place that issue yet. A quoted title SHALL name no issue of an outside account, placed by intake or not, because any account can copy a title (`roadmap-author-trust`).

#### Scenario: A task that waits for another issue
- **WHEN** the Dependencies section of a New `type/task` item names an open issue
- **THEN** the check takes the item only after that issue closed

#### Scenario: An outside account copies the title of the blocker
- **WHEN** a task names an issue by its quoted title, and an outside account opens an issue with that title
- **THEN** the check takes the task only when the first issue is closed, also when intake placed the copy
