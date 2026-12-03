## MODIFIED Requirements

### Requirement: The due_steps pure function routes pull request states
`due_steps(state)` SHALL return the due actions of a pull request and `()` when a live unit holds it. For `FAILED`, bot PRs with fixable check classes get `fix_checks` (delivery drafts only when a unit owns the check, else `stop`), and claimed or stopped bot PRs get `()`. For `CONFLICT`, person PRs get `comment_conflict`, claimed or stopped bot PRs get `()`, unclaimed delivery drafts get `fix_conflict` when `conflict_repairs` holds else `stop`, and other unclaimed bot PRs get `fix_conflict`.

#### Scenario: Bot pull request is ready
- **WHEN** a bot pull request has all checks passing
- **THEN** `due_steps` returns the `ready` step

#### Scenario: Person pull request has a conflict
- **WHEN** a person pull request has merge conflicts with the default branch
- **THEN** `due_steps` returns the `comment_conflict` step

#### Scenario: Pull request is merged or closed
- **WHEN** a pull request is merged or closed
- **THEN** `due_steps` returns `status_sync` (and `cleanup` if it is a plan)

#### Scenario: A bot pull request with a failed test check
- **WHEN** a bot pull request has a failed `Tests & Coverage (shard 2)` check and a failed `Tests & Coverage` check
- **THEN** `due_steps` returns `fix_checks`, and the check of the unit is the shard

#### Scenario: A claimed bot pull request with a failed test check
- **WHEN** a bot pull request, a draft or a ready one, has a failed `Tests & Coverage` check, and an owner label of an agent or a person claims its item or the pull request
- **THEN** `due_steps` returns `()`, and the watch row creates no fix-checks Job

#### Scenario: The claim of the Service leaves the fix unit due
- **WHEN** a bot pull request has a failed `Tests & Coverage` check, and `owner/service` is the only owner label on its item and on the pull request
- **THEN** `due_steps` returns `fix_checks`

#### Scenario: A failed title check gets no fix unit
- **WHEN** a delivery draft has a failed `Semantic PR title` check
- **THEN** `due_steps` returns `stop` and no `fix_checks`

#### Scenario: A cancelled check of a delivery draft
- **WHEN** the `Tests & Coverage` check of a delivery draft is cancelled
- **THEN** `due_steps` returns `stop`

#### Scenario: A delivery draft whose unit ended
- **WHEN** a delivery draft in mode `on` has a failed `Tests & Coverage` check whose unit ended with no repair
- **THEN** `due_steps` returns `stop` and no `fix_checks`

#### Scenario: Bot pull request routing for CONFLICT
- **WHEN** `due_steps` evaluates an unclaimed bot pull request with `PRVerdict.CONFLICT`
- **THEN** it returns `(DueStep.FIX_CONFLICT,)`
