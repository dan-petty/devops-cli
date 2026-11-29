# openspec-scaffold Specification

## Purpose
Scaffold an OpenSpec change folder in project form for an issue with pre-filled templates.

## Requirements

### Requirement: The command creates the change folder
`devops openspec new` SHALL create an OpenSpec change folder named `<issue>-<slug>` containing `.openspec.yaml`, `proposal.md`, `design.md`, and `tasks.md` in project form.

#### Scenario: Scaffold a new change
- **WHEN** an author runs `devops openspec new 3203 --title 'feat(openspec): scaffold the change folder'`
- **THEN** `openspec/changes/3203-scaffold-the-change-folder/` is created with the four files

### Requirement: The output names the branch of the checkout
`devops openspec new` SHALL name the branch of the checkout in its output, and SHALL name `HEAD detached` when HEAD is detached.

#### Scenario: The checkout is on the default branch
- **WHEN** the checkout is on `main` and the author runs `devops openspec new 4593 --title "fix(openspec): alpha"`
- **THEN** the output holds `Created openspec/changes/4593-alpha on branch main.` and `Branch:  main`

#### Scenario: HEAD is detached
- **WHEN** HEAD is detached and the author runs the command
- **THEN** the output holds `Branch:  HEAD detached`, holds no `on branch`, and creates `openspec/changes/4593-alpha/`

### Requirement: The folder takes the slug of the branch of the issue
The command SHALL take the slug of the change folder from the branch of the checkout when that branch is `<type>/<issue>-<slug>` for the same issue, and from the title otherwise.

#### Scenario: The branch slug differs from the title slug
- **WHEN** the worktree is on `fix/4593-alpha` and the author runs `devops openspec new 4593 --title "fix(openspec): beta"`
- **THEN** the command creates `openspec/changes/4593-alpha/` and no folder `openspec/changes/4593-beta/`

### Requirement: A branch of another issue is a suggestion
When the branch of the checkout does not name the same issue, the command SHALL state that the computed branch name is a suggestion and that the checkout is not on it.

#### Scenario: The checkout is on another issue
- **WHEN** the checkout is on `docs/5225-adr-front-matter-and-rules` and the author runs `devops openspec new 4593 --title "fix(openspec): alpha"`
- **THEN** the output holds `Branch:  docs/5225-adr-front-matter-and-rules` and `The branch fix/4593-alpha is a suggestion for this change. This checkout is not on it.`

### Requirement: The dry run names the folder and branch of a real run
The dry run SHALL name the folder and the branch that a real run creates in the same checkout, and SHALL create no folder.

#### Scenario: The dry run is in a worktree on the branch of the issue
- **WHEN** the worktree is on `fix/4593-alpha` and the author runs `devops openspec new 4593 --dry-run --title "fix(openspec): beta"`
- **THEN** the output holds `Would create openspec/changes/4593-alpha on branch fix/4593-alpha.` and `Branch: fix/4593-alpha`, and no folder is created

### Requirement: Scaffold Why comment has no closing keyword
`scaffold_proposal` SHALL cite the issue number in the `Why` comment without any GitHub closing keyword.

#### Scenario: Scaffold proposal text
- **WHEN** a test calls `scaffold_proposal(5345)`
- **THEN** the `Why` section cites `#5345` and does not contain `Closes #5345` or trigger `closing_keyword_in`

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
