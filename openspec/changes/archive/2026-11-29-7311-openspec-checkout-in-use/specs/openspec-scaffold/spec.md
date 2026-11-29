## ADDED Requirements

### Requirement: New writes the working checkout
`devops openspec new` SHALL create the change folder in the checkout that holds the current working directory, including a linked worktree of another repository below a workspace.

#### Scenario: Linked worktree of another repository
- **WHEN** `devops openspec new 284 --repo dan-petty/homelab` runs from a linked worktree of a temporary clone below a temporary workspace
- **THEN** `openspec/changes/284-*` is written in that linked worktree and not in the outer workspace checkout

### Requirement: Repo mismatch stops before a write
`devops openspec new --repo` MUST stop with exit code 1 before writing when the `origin` remote of the working checkout names another repository.

#### Scenario: Requested repository differs from origin
- **WHEN** `devops openspec new 284 --repo dan-petty/other` runs in a checkout whose `origin` is `dan-petty/homelab`
- **THEN** the command exits 1, creates no change folder, and prints a message naming `dan-petty/other` and `dan-petty/homelab`

### Requirement: Repo guard stops a checkout with no origin
`devops openspec new --repo` MUST stop with exit code 1 before writing when the working checkout has no `origin` remote.

#### Scenario: Requested repository with no origin
- **WHEN** `devops openspec new 284 --repo dan-petty/homelab` runs in a checkout with no `origin` remote
- **THEN** the command exits 1, creates no change folder, and prints a message naming `dan-petty/homelab` and stating the checkout has no origin
