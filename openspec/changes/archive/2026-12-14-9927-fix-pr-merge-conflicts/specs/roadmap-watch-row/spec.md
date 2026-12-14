## MODIFIED Requirements

### Requirement: The due_steps pure function routes pull request states
`due_steps(state)` SHALL return the due actions of a pull request and `()` when held by a live unit. Unclaimed ready bot PRs with failed required checks or conflicts SHALL return `draft` while `draft_cycles < 3` and `stop` at cycle 3 (`#5505`). For `CONFLICT`, stopped items, forks, and untrusted authors SHALL return `()`; other trusted same-repo PRs SHALL route to `fix_conflict` (or `stop` for unowned delivery drafts), with no conflict comment.

#### Scenario: Bot pull request is ready
- **WHEN** a bot pull request has all checks passing
- **THEN** `due_steps` returns the `ready` step

#### Scenario: Person pull request has a conflict
- **WHEN** a same-repo pull request from a trusted person has merge conflicts with the default branch
- **THEN** `due_steps` returns the `fix_conflict` step and posts no conflict comment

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

## REMOVED Requirements

### Requirement: A pull request holds one conflict comment
**Reason**: The watch row fixes merge conflicts on trusted same-repo pull requests instead of posting conflict comments (#9927).
**Migration**: Replaced by `The watch row posts no merge conflict comment`.

### Requirement: The watch row starts a fix-conflict Job from its due predicate
**Reason**: The watch row now starts `fix-conflict` Jobs for all open trusted same-repo pull requests (including person, claimed, and non-roadmap pull requests) with no conflict commenting (#9927).
**Migration**: Replaced by `The watch row starts a fix-conflict Job for trusted same-repo conflicts`.

## ADDED Requirements

### Requirement: The watch row starts a fix-conflict Job for trusted same-repo conflicts
The watch row SHALL start one `fix-conflict` Job through `job_launcher` when `due_steps` returns `DueStep.FIX_CONFLICT` for a trusted same-repo PR targeting the default branch, with no live unit, no stopped item, no due mark, and no conflict comment. Non-roadmap PR conflict outcomes SHALL persist in `watch.json`. Forks, untrusted authors, and stopped items SHALL get neither a comment nor a Job.

#### Scenario: An unclaimed bot pull request with a conflict starts a Job
- **WHEN** `watch_round` evaluates a bot pull request with `PRVerdict.CONFLICT` while `roadmap.fix_conflict.mode` is `on`
- **THEN** the launcher creates one `devops-cli-runner` Job named from `RepoRef.unit_name(FIX_CONFLICT, "<pr>:<base>:<head>", item)` using the row of the fix-conflict Job (`runner_size`, 1 CPU with 512Mi) and args holding `roadmap step fix-conflict` with `--pull N` and `--confirm`

#### Scenario: A second create of the same conflict unit returns 409
- **WHEN** the launcher attempts to create a `fix-conflict` Job whose `<pr>:<base>:<head>` unit already exists
- **THEN** `ClusterJobExistsError` (`409`) is handled as `existed` and the cluster retains one Job

#### Scenario: Trusted person, claimed, and non-roadmap pull requests start a Job
- **WHEN** a same-repo pull request from a trusted person, a claimed bot pull request, or a non-roadmap same-repo pull request targeting the default branch has `PRVerdict.CONFLICT`
- **THEN** each starts one `fix-conflict` Job without converting ready person or claimed pull requests to draft and without posting any conflict comment

#### Scenario: Fork, untrusted, and stopped pull requests get no Job and no comment
- **WHEN** a fork pull request, a pull request from an untrusted external author, or a pull request of a stopped item has `PRVerdict.CONFLICT`
- **THEN** the watch row posts zero conflict comments and creates zero Jobs

#### Scenario: Plan mode writes zero GitHub requests
- **WHEN** `watch_round` launches a `fix-conflict` unit with `roadmap.fix_conflict.mode` set to `plan`
- **THEN** zero GitHub write requests occur and the Job args omit `--confirm`

#### Scenario: Workflow documentation and glossary describe the fix-conflict Job
- **WHEN** `docs/ROADMAP_WORKFLOW.md` and `CONTEXT.md` describe conflict handling and Step jobs
- **THEN** they state that the watch row starts a `fix-conflict` Job from its due predicate with no due mark

### Requirement: The watch row posts no merge conflict comment
The watch row SHALL NOT post or edit merge conflict comments on open pull requests. Conflicting same-repo pull requests from trusted authors and bots SHALL route to `fix_conflict` instead, and forks, untrusted authors, and stopped items SHALL get neither a comment nor a `fix-conflict` Job.

#### Scenario: A conflicting person pull request gets no conflict comment
- **WHEN** a same-repo pull request from a trusted person has a merge conflict with the default branch
- **THEN** the row posts zero conflict comments and queues one `fix-conflict` Job

#### Scenario: A legacy watch ledger with commented_head still loads
- **WHEN** `watch.json` on disk holds an entry with `commented_head`
- **THEN** `WatchLedger.read` loads the ledger cleanly and ignores the legacy key
