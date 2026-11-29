## ADDED Requirements

### Requirement: Check reads the working checkout
`devops openspec check` SHALL validate the checkout that holds the current working directory, including a linked worktree of another repository below a workspace.

#### Scenario: Check from a linked worktree
- **WHEN** `devops openspec check` runs from a linked worktree holding an invalid active change below an outer workspace checkout
- **THEN** the command reports findings under the linked worktree and no finding from the outer workspace checkout
