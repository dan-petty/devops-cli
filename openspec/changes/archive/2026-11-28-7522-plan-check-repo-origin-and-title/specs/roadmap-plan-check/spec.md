## MODIFIED Requirements

### Requirement: The command waits for a pending title check
The plan-check command SHALL poll the `Semantic PR title` check (or a caller-prefixed reusable workflow check ending with ` / Semantic PR title`) until its state is terminal or the wait limit of 120 seconds elapses, at an interval of 5 seconds.

#### Scenario: A pending check becomes a pass
- **WHEN** the first read gives `in_progress` and the next read gives `success`
- **THEN** the command reports no problem and no note for `semantic-pr-title`

#### Scenario: A pending check at the wait limit
- **WHEN** every read within the wait limit gives `in_progress`
- **THEN** the result holds one note for `semantic-pr-title` and no problem for it

#### Scenario: A failed title check
- **WHEN** the check summary holds `semantic-pr-title` with the state `failure`
- **THEN** the result holds a problem that names `semantic-pr-title` and its state

#### Scenario: A successful title check
- **WHEN** the check summary holds `semantic-pr-title` with the state `success`
- **THEN** the result holds no problem that names `semantic-pr-title`

#### Scenario: A reusable workflow title check passes
- **WHEN** the check summary holds `PR title / Semantic PR title` with state `success`
- **THEN** the result holds no problem that names `semantic-pr-title`

#### Scenario: An unprefixed similar check name is ignored
- **WHEN** the check summary holds only `Other Semantic PR title` with state `success`
- **THEN** the result holds a missing check problem for `semantic-pr-title`

## ADDED Requirements

### Requirement: Cross-repository plan checks fetch from the target repository
When `--repo` names a repository different from `source`'s `origin`, `plan_check` SHALL fetch both the pull request head commit and missing base commit from `https://github.com/<repo>.git` instead of `origin` or `origin/<base_ref>`.

#### Scenario: Fetching head and base across repositories
- **WHEN** `plan_check` checks a pull request of `other/repo` from a checkout whose `origin` is `example/roadmap`
- **THEN** git fetch targets `https://github.com/other/repo.git` for both head and base commits without resolving `origin/<base_ref>`
