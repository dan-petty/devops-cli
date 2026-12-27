# main-checkout-root Specification

## Purpose

The main checkout of the repository that holds a path, so a caller that needs the repository finds the clone or its main checkout when the path sits under `repos/` of a workspace or in a linked worktree.

## Requirements

### Requirement: A path resolves to the main checkout of its repository
`devops_cli.core.repo.main_checkout_of(path)` SHALL return the main checkout of the repository that holds `path`. For a path in a clone under `repos/` of a workspace, it SHALL return the clone, and for a path in a linked worktree it SHALL return the main checkout of that worktree.

#### Scenario: A path inside a workspace clone
- **WHEN** a test makes a workspace folder with `AGENTS.md` and `.git`, a clone at `repos/owner/name`, and calls `main_checkout_of` with a path inside the clone
- **THEN** the function returns the clone, and the returned path has the name `name`

#### Scenario: A path inside a linked worktree of a workspace clone
- **WHEN** a test makes a linked worktree of the clone at `repos/owner/name` and calls `main_checkout_of` with a path inside the worktree
- **THEN** the function returns the clone, and the returned path has the name `name`

### Requirement: Workspace callers keep the workspace root
`devops_cli.core.repo.main_worktree_root(path)` SHALL keep returning the workspace folder for a path inside a clone under `repos/` of that workspace.

#### Scenario: main_worktree_root in a workspace clone
- **WHEN** a test calls `main_worktree_root` with a path inside a clone at `repos/owner/name` of a workspace folder with `AGENTS.md` and `.git`
- **THEN** the function returns the workspace folder
