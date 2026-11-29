## ADDED Requirements

### Requirement: Archive reads the working checkout
`devops openspec archive` SHALL archive the change of the checkout that holds the current working directory, including a linked worktree of another repository below a workspace.

#### Scenario: Archive from a linked worktree
- **WHEN** `devops openspec archive <change>` runs from a linked worktree of a temporary clone below a temporary workspace
- **THEN** the change is archived under `openspec/changes/archive/` in that linked worktree and not in the outer workspace checkout
