## ADDED Requirements

### Requirement: The guard looks at the other linked worktrees

The related checkouts of `devops tf deploy-cloud` SHALL also be the other linked worktrees of the repository of the infra checkout. The command SHALL find them without a process. It SHALL skip a worktree whose folder is gone, and a path that now holds another repository.

#### Scenario: The state is in a topic worktree

- **WHEN** `--auto-approve` runs in the main checkout or in a second linked worktree, and only a first linked worktree holds a state for the provider
- **THEN** the command names the folder of the first worktree, exits 1 and starts no process

#### Scenario: A dry run and a deploy that asks

- **WHEN** the main checkout holds no state and a linked worktree holds one
- **THEN** `--dry-run` warns, exits 0 and starts no process, and a run without `--auto-approve` asks before it starts a process

#### Scenario: The folder of a worktree is gone

- **WHEN** `--auto-approve` runs in the main checkout, and Git still lists a worktree whose folder a person deleted or at whose path another repository lies
- **THEN** `tofu init` and `tofu apply` start in the main checkout

#### Scenario: The entry of the deploying worktree is pruned

- **WHEN** `--auto-approve` runs in a worktree whose entry Git pruned, and another linked worktree of the repository holds a state
- **THEN** the command names the folder of the other worktree, exits 1 and starts no process

#### Scenario: The deploying checkout holds the state

- **WHEN** `--auto-approve` runs in a checkout that holds a state for the provider, and another linked worktree holds one too
- **THEN** `tofu init` and `tofu apply` start in the checkout
