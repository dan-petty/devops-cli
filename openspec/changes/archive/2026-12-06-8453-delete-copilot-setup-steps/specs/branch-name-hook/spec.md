## REMOVED Requirements

### Requirement: The branch-name hook accepts a copilot branch
**Reason**: The Copilot cloud agent is kept off (#5147) and its setup workflow and branch form are removed (#8453).
**Migration**: None.

### Requirement: The branch-name rule keeps its refusal for other names
**Reason**: Superseded by `The branch-name hook refuses unrecognized branch names` without the retired Copilot branch exception (#8453).
**Migration**: See `The branch-name hook refuses unrecognized branch names`.

### Requirement: The hook states both accepted branch forms
**Reason**: Consolidated into `Accept the template branch in the hook`, which now states both remaining accepted branch forms (`<type>/<issue>-<slug>` and `ci/repository-template`) (#8453).
**Migration**: See `Accept the template branch in the hook`.

## ADDED Requirements

### Requirement: The branch-name hook refuses unrecognized branch names
The `branch-name` hook SHALL refuse each branch name that is neither `<type>/<issue>-<slug>` nor `ci/repository-template`, including Copilot cloud agent branch names.

#### Scenario: Unrecognized branch names fail the hook
- **WHEN** `uv run pytest -n 0 -q tests/git/test_branch_form.py` runs
- **THEN** the `branch-name` pattern refuses a Copilot branch name while accepting `fix/123-login` and `ci/repository-template`

## MODIFIED Requirements

### Requirement: Accept the template branch in the hook
The `branch-name` pre-commit hook MUST accept exact branch name `ci/repository-template` alongside `<type>/<issue>-<slug>`, and state both in its name and comment.

#### Scenario: Template branch passes the hook
- **WHEN** `.pre-commit-config.yaml` checks `ci/repository-template` against `ci/other`
- **THEN** the hook `--pattern` accepts `ci/repository-template` and refuses `ci/other`
