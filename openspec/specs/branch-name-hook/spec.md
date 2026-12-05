# branch-name-hook Specification

## Purpose
The branch-name pre-commit hook refuses a commit on a branch outside the accepted forms, and it accepts the copilot branch that the Copilot cloud agent works on.

## Requirements

### Requirement: The branch-name hook accepts a copilot branch
The `branch-name` hook SHALL accept each branch name of the form `copilot/<slug>` that the Copilot cloud agent creates, so a commit on it gets no refusal from the hook.

#### Scenario: copilot branch names pass the hook
- **WHEN** `uv run pre-commit run branch-name --all-files` evaluates `copilot/fix-login-bug`, `copilot/sub-pr-12` and `copilot/fix-4773`
- **THEN** no name triggers a refusal from the `branch-name` hook

### Requirement: The branch-name rule keeps its refusal for other names
The `branch-name` hook SHALL refuse each branch name that is neither `<type>/<issue>-<slug>` nor `copilot/<slug>`.

#### Scenario: a name outside both forms fails
- **WHEN** `uv run pre-commit run branch-name --all-files` evaluates `copilot/`, `copilot/Fix-login`, `copilot/fix_login` and `feature/12-widget`
- **THEN** the `branch-name` hook refuses each of them

### Requirement: The hook states both accepted branch forms
The name of the `branch-name` hook and the comment above it SHALL state both accepted branch forms.

#### Scenario: the hook text names copilot
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `.pre-commit-config.yaml` and `uv run pre-commit run branch-name --all-files` runs
- **THEN** the hook name and configuration document both `<type>/<issue>-<slug>` and `copilot/`

### Requirement: Accept the template branch in the hook
The `branch-name` pre-commit hook MUST accept exact branch name `ci/repository-template` alongside `<type>/<issue>-<slug>` and `copilot/<slug>`, and state all three in its name and comment.

#### Scenario: Template branch passes the hook
- **WHEN** `.pre-commit-config.yaml` checks `ci/repository-template` against `ci/other`
- **THEN** the hook `--pattern` accepts `ci/repository-template` and refuses `ci/other`
