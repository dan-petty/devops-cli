# branch-name-hook Specification

## Purpose
The branch-name pre-commit hook refuses a commit on a branch outside the accepted forms.

## Requirements

### Requirement: Accept the template branch in the hook
The `branch-name` pre-commit hook MUST accept exact branch name `ci/repository-template` alongside `<type>/<issue>-<slug>`, and state both in its name and comment.

#### Scenario: Template branch passes the hook
- **WHEN** `.pre-commit-config.yaml` checks `ci/repository-template` against `ci/other`
- **THEN** the hook `--pattern` accepts `ci/repository-template` and refuses `ci/other`

### Requirement: The branch-name hook refuses unrecognized branch names
The `branch-name` hook SHALL refuse each branch name that is neither `<type>/<issue>-<slug>` nor `ci/repository-template`, including Copilot cloud agent branch names.

#### Scenario: Unrecognized branch names fail the hook
- **WHEN** `uv run pytest -n 0 -q tests/git/test_branch_form.py` runs
- **THEN** the `branch-name` pattern refuses a Copilot branch name while accepting `fix/123-login` and `ci/repository-template`
