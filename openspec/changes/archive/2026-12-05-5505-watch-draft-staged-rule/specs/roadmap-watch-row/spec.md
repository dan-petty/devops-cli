## MODIFIED Requirements

### Requirement: The due_steps pure function routes pull request states
`due_steps(state)` SHALL return the due actions of a pull request and `()` when a live unit holds it. For ready bot PRs (`not state.draft and not state.delivery`), failed required checks or merge conflicts SHALL return `draft` while `draft_cycles < 3` and `stop` at cycle 3 (`#5505`). For `FAILED` drafts, bot PRs with fixable check classes get `fix_checks` (delivery drafts only when a unit owns the check, else `stop`), and claimed or stopped bot PRs get `()`. For `CONFLICT` drafts, claimed or stopped bot PRs get `()`, unclaimed delivery drafts get `fix_conflict` when `conflict_repairs` holds else `stop`, and other unclaimed bot drafts get `fix_conflict`; person PRs get `comment_conflict`.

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
- **WHEN** `due_steps` evaluates an unclaimed bot pull request draft with `PRVerdict.CONFLICT`
- **THEN** it returns `(DueStep.FIX_CONFLICT,)`

#### Scenario: Ready bot pull request with failed required check drafts
- **WHEN** `watch` reads a ready bot pull request whose required check failed and `watch.cycles` is below 3
- **THEN** `due_steps` returns `draft`, `mark_draft` runs, and `watch.cycles` increments by 1

#### Scenario: Ready bot pull request stops on fourth cycle
- **WHEN** `watch.cycles` is 3 for the pull request and a required check fails or a conflict persists
- **THEN** 0 draft requests are sent and a `Blocked` stop with `FailureAction.WAIT` is written

## ADDED Requirements

### Requirement: Staged effort items keep one path via due_jobs
`watch` SHALL query `due_jobs` for Staged plan drafts and SHALL send no ready request when `due_jobs` names `implement` for that item head (`#5505`).

#### Scenario: Effort item stays draft
- **WHEN** `due_jobs` names `implement` for a Staged item head with passing checks
- **THEN** `watch_round` sends 0 ready requests and leaves `stage.ready` unset

### Requirement: GraphQL hold retries with exit code 75
`watch` and `ready` SHALL raise with exit code `75` (`CONST_EXIT_TEMPFAIL`) without writing further item marks or conflict/status updates when a ready or draft write fails with a retryable hold error (`#5505`).

#### Scenario: Hold error exits 75
- **WHEN** `mark_draft` fails with a GraphQL hold or rate-limit error
- **THEN** the error carries `exit_code == 75` and `watch.cycles` stays unchanged
