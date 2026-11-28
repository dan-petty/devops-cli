## ADDED Requirements

### Requirement: The watch row starts a fix-conflict Job from its due predicate
The watch row SHALL start one `fix-conflict` Job through the shared `job_launcher` seam when `due_steps` returns `DueStep.FIX_CONFLICT` for an unclaimed, unstopped bot pull request with a `CONFLICT` verdict and no live unit, writing no due mark. A pull request that a person wrote SHALL receive one conflict comment and no Job.

#### Scenario: An unclaimed bot pull request with a conflict starts a Job
- **WHEN** `watch_round` evaluates a bot pull request with `PRVerdict.CONFLICT` and no owner label or claim while `roadmap.fix_conflict.mode` is `on`
- **THEN** the launcher creates one `devops-cli-runner` Job named from `RepoRef.unit_name(FIX_CONFLICT, "<pr>:<base>:<head>", item)` using `RUNNER_SIZES[0]` and args holding `roadmap step fix-conflict` with `--pull N` and `--confirm`

#### Scenario: A second create of the same conflict unit returns 409
- **WHEN** the launcher attempts to create a `fix-conflict` Job whose `<pr>:<base>:<head>` unit already exists
- **THEN** `ClusterJobExistsError` (`409`) is handled as `existed` and the cluster retains one Job

#### Scenario: A person pull request or claimed bot pull request gets no Job
- **WHEN** a person pull request or an owner-claimed bot pull request has `PRVerdict.CONFLICT`
- **THEN** a person pull request gets one conflict comment and no Job, and a claimed bot pull request gets neither comment nor Job

#### Scenario: Plan mode writes zero GitHub requests
- **WHEN** `watch_round` launches a `fix-conflict` unit with `roadmap.fix_conflict.mode` set to `plan`
- **THEN** zero GitHub write requests occur and the Job args omit `--confirm`

#### Scenario: Workflow documentation and glossary describe the fix-conflict Job
- **WHEN** `docs/ROADMAP_WORKFLOW.md` and `CONTEXT.md` describe conflict handling and Step jobs
- **THEN** they state that the watch row starts a `fix-conflict` Job from its due predicate with no due mark

## MODIFIED Requirements

### Requirement: The due_steps pure function routes pull request states
`due_steps(state)` SHALL return the due actions of a pull request and `()` when a live unit holds it. For `FAILED`, bot PRs with fixable check classes get `fix_checks` (delivery drafts only when a unit owns the check, else `stop`). For `CONFLICT`, person PRs get `comment_conflict`, claimed or stopped bot PRs get `()`, unclaimed delivery drafts get `fix_conflict` when `conflict_repairs` holds else `stop`, and other unclaimed bot PRs get `fix_conflict`.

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
