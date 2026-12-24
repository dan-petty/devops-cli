# pr-merge-readiness Specification

## Purpose
How `devops pr ready` and `devops pr monitor` judge a pull request from the one merge-readiness verdict that `devops pr check-readiness` prints, and map it to their exit codes.

## Requirements

### Requirement: The monitor waits until the checks settle and names every blocker
`devops pr monitor` SHALL keep waiting while a check of the head commit runs, whatever other blockers it sees. When no check runs, it SHALL return once, naming every blocker, and SHALL exit 1 when a check failed or could not be read, 2 for any other blocker, 0 with no blocker, and 3 when its timeout passes first. A merged pull request SHALL exit 0 and a closed unmerged pull request SHALL exit 2, whatever blockers it holds.

#### Scenario: A check fails after an open thread is first seen
- **WHEN** the head commit has two running checks and one unresolved review thread, and on the next poll one check passed and the other failed
- **THEN** the monitor reads the pull request twice, exits 1, and names the failed check and the thread

#### Scenario: The checks still run at the timeout
- **WHEN** a check of the head commit still runs when the timeout passes
- **THEN** the monitor exits 3 and names the running check

#### Scenario: Closed without merge during monitoring
- **WHEN** a poll reads the state closed and merged false
- **THEN** the monitor exits 2 and names no check

### Requirement: A pull request that cannot be read stops pr ready
`devops pr ready` SHALL stop with exit 1 and name the error when it cannot read the pull request.

#### Scenario: The read fails
- **WHEN** GitHub answers the read of the pull request with an error
- **THEN** `pr ready` exits 1, names the error, and does not mark the pull request ready

### Requirement: A branch behind its base is no blocker
No readiness command SHALL block a pull request because its branch is behind its base.

#### Scenario: The branch is behind
- **WHEN** GitHub reports `mergeable: true` and `mergeable_state: behind`, and nothing else blocks
- **THEN** the verdict has no blocker

### Requirement: pr ready asks the readiness function
`devops pr ready` SHALL ask `draft_readiness` for a draft, with the word of the author given, unless `--undo` is passed. It SHALL exit 1 for a refusal and give the count of the unticked tasks of an implement pull request, and SHALL exit 8 for a wait. A read of the item that fails SHALL stop the command with exit 1 and the error. `devops pr ready` SHALL pass undeclared `gh` arguments through and SHALL exit 2 with no `gh` call when given `-m`, `--monitor`, or `-f`.

#### Scenario: A partial implement pull request
- **WHEN** a person runs `devops pr ready` for a draft whose item holds `implement.pr` of it and whose `tasks.md` has an unticked task
- **THEN** the command exits 1, prints the count, and marks nothing

#### Scenario: The exit codes of the checks stay
- **WHEN** the draft has a running check, a failed check, or unread checks
- **THEN** the command exits 8, 1 and 1

#### Scenario: A branch with no item
- **WHEN** the head branch names no issue, the checks pass and nothing else blocks
- **THEN** the command marks the pull request ready as before

#### Scenario: The record cannot be read
- **WHEN** GitHub refuses the read of the item that the head branch names
- **THEN** the command exits 1 with the error and marks nothing

#### Scenario: Undo marks a pull request as draft without checking readiness
- **WHEN** a person runs `devops pr ready 42 --undo`
- **THEN** `pr ready` sends `gh pr ready 42 --undo` through `mark_draft` without calling `draft_readiness`

### Requirement: check-readiness names the unticked group
`devops pr check-readiness` SHALL add one blocker and exit non-zero when `draft_readiness` refuses an implement pull request, and the blocker SHALL give the reason, which counts the unticked tasks. It SHALL add none for a pull request with no recorded item. A read of the item that fails SHALL be a blocker that names the error.

#### Scenario: A partial implement pull request blocks
- **WHEN** a user runs `devops pr check-readiness` for an implement pull request with an unticked task
- **THEN** the command exits non-zero and prints the count of the unticked tasks

#### Scenario: A complete implement pull request
- **WHEN** every task of the archived `tasks.md` is ticked and the other rules pass
- **THEN** the command adds no readiness blocker

#### Scenario: A pull request with no recorded item
- **WHEN** the head branch names no issue
- **THEN** the command adds no readiness blocker and reads no item

### Requirement: One conflict judgment
`devops pr check-readiness`, the implement watch and the Service row `pr_conflicts` SHALL judge a merge conflict with the one function `merge_conflict`. It SHALL return True when `mergeable` is false or the state is `dirty` or `conflicting`, None when `mergeable` is null or the state is `unknown` or empty, and False else.

#### Scenario: The row and check-readiness on one pull request
- **WHEN** the pull request payload holds `mergeable` false with `mergeable_state` `dirty`
- **THEN** `merge_conflict` reports a conflict and the row posts the conflict comment

#### Scenario: A pull request that is only behind
- **WHEN** the pull request payload holds `mergeable` true with `mergeable_state` `behind`
- **THEN** `merge_conflict` reports no conflict and the row posts no comment

#### Scenario: A state that GitHub has not computed
- **WHEN** the pull request payload holds `mergeable` null with `mergeable_state` `unknown`
- **THEN** `merge_conflict` returns None and the row posts no comment

### Requirement: pr ready does not wait for checks in a repository with no CI

When gh answers `no checks reported` for the pull request, and the rules of its base branch hold
no `required_status_checks` rule, the merge readiness verdict SHALL add no pending-check blocker
and SHALL name the missing CI in an INFO advisory. GitHub merges such a pull request with no
check. For a draft, `devops pr ready` SHALL say so, SHALL NOT judge the checks or warn of them, and SHALL mark
the pull request ready with no `--force` when nothing else blocks.

#### Scenario: A repository with no CI

- **WHEN** the pull request is a draft with no other blocker, gh answers `no checks reported` and the rules of `main` hold no
  `required_status_checks` rule
- **THEN** `pr ready` names the repository, says that the rules of `main` require no check,
  marks the pull request ready, and exits 0 with no warning about "no checks reported"

#### Scenario: A push-only workflow

- **WHEN** the pull request is a draft with no other blocker, the only workflow of the repository has `push` and `workflow_dispatch` triggers, so gh
  answers `no checks reported`, and the rules of `main` require no check
- **THEN** `pr ready` marks the pull request ready and exits 0

#### Scenario: A path filter that skips every changed file

- **WHEN** the pull request is a draft with no other blocker, the `paths` filter of the `pull_request` workflow skips every changed file, so gh
  answers `no checks reported`, and the rules of `main` require no check
- **THEN** `pr ready` marks the pull request ready and exits 0

### Requirement: Readiness reads the file list at the merge base
The command `devops pr check-readiness` SHALL read the files a pull request changes from the compare endpoint of the tip of the base branch and the head commit, and MUST NOT compare from the `base.sha` of the pull request payload.

#### Scenario: A moved merge base
- **WHEN** The pull request branch holds a merge commit that moves its merge base, and the payload's `base.sha` and the pulls files endpoint still name the old base.
- **THEN** The readiness read asks for the compare of the base branch and the head commit, judges the files of that answer, and no compare request of the run names the payload's `base.sha`.

#### Scenario: No pulls files request
- **WHEN** The readiness run reads the changed files of a pull request.
- **THEN** No request path of the run ends with the pulls files path, and the verdict holds no grounding blocker that names an archived change folder of another issue.

### Requirement: The compare names the head by its commit sha
The command `devops pr check-readiness` SHALL name the compare's head by the head commit sha, also when the head repository differs from the base repository.

#### Scenario: A pull request from a fork
- **WHEN** The pull request payload gives a head repository that is not the base repository.
- **THEN** The compare request names the head by its commit sha, the commit whose checks the run reads.

### Requirement: A compare answer at the file limit is reported
The command `devops pr check-readiness` SHALL report a compare answer that holds GitHub's limit of 300 files as a possibly truncated file list, and SHALL name that limit.

#### Scenario: The compare answer holds 300 files
- **WHEN** The compare endpoint returns exactly 300 files.
- **THEN** The readiness output names GitHub's limit of 300 files and holds no grounding blocker that names a change folder missing from the list.

#### Scenario: The rules that read no file still apply
- **WHEN** The compare endpoint returns exactly 300 files, and the pull request closes two issues.
- **THEN** The verdict holds the blockers of the closing issues beside the one blocker that names the limit.

#### Scenario: No suppression is named for a partial list
- **WHEN** The compare endpoint returns exactly 300 files, one of them is a path that a review.toml suppression covers, and the base keeps no change folders.
- **THEN** The verdict names no suppression and holds one warning that names the limit.

#### Scenario: An implement draft at the limit
- **WHEN** The compare answer of an implement pull request holds exactly 300 files.
- **THEN** The draft readiness refuses the pull request with a reason that names GitHub's limit of 300 files.

### Requirement: The monitor reads the pull request state on every poll
The command `devops pr monitor` SHALL read the pull request `state` on every poll and SHALL make no further poll once it reads a merged or a closed pull request.

#### Scenario: Closed during monitoring
- **WHEN** A poll reads the state closed and merged false, and the settle time has not passed.
- **THEN** The monitor makes no further poll, reads no check and no review, and returns the closed result.

#### Scenario: Merged during monitoring
- **WHEN** A poll reads merged true, and the settle time has not passed.
- **THEN** The monitor makes no further poll, reads no check and no review, and returns the merged result.

### Requirement: The monitor reports a terminal pull request with no check count
The command `devops pr monitor` SHALL report a merged or a closed pull request in one line naming its state, with no check count and no ready line.

#### Scenario: Merged output
- **WHEN** A poll reads merged true.
- **THEN** The output holds `PR #<number> is merged.`, holds no `Checks:` line and no `READY FOR MERGING`, and the exit code is 0.

#### Scenario: Closed output
- **WHEN** A poll reads the state closed and merged false.
- **THEN** The output holds `PR #<number> is closed.`, holds no `Checks:` line and no `READY FOR MERGING`, and the exit code is 2.

### Requirement: The markdown names a merged pull request as merged
The command `devops pr monitor --format markdown` SHALL name a merged pull request as merged and a closed unmerged pull request as closed, and MUST NOT call either ready.

#### Scenario: Markdown of a merged pull request
- **WHEN** The monitor's result is a merged pull request and the format is markdown.
- **THEN** The state line is `**State**: merged`, and the exit code is 0.

#### Scenario: Markdown of a closed pull request
- **WHEN** The monitor's result is a closed unmerged pull request and the format is markdown.
- **THEN** The state line is `**State**: closed`, and the exit code is 2.

### Requirement: The check-readiness plan lists the compare request
The command `devops pr check-readiness --dry-run` SHALL list the compare request that reads the file list and MUST NOT list the pulls files request.

#### Scenario: Request plan of check-readiness
- **WHEN** The dry-run plan of the command is rendered.
- **THEN** The plan holds a request whose target is `compare/<base-ref>...<head-sha>`, and holds no target that ends with the pulls files path.

### Requirement: The latest run of each check counts, except a skipped run of a named check
`read_check_runs`, the REST reader of the roadmap readiness rows, SHALL keep only the latest run of each check, whatever its conclusion. A check SHALL be the name of the run and the id of the app that reports it. The time of a run SHALL be its `started_at`, else its `completed_at`. A run with no time, and each run at the latest time of its check, SHALL stay. A skipped run of a check that the caller names SHALL NOT replace a passed run of it.

#### Scenario: A newer run passes after an older run failed
- **WHEN** the head commit has a failed run of Fail-to-Pass Check and a newer passed run of it in another check suite
- **THEN** `read_check_runs` keeps only the passed run

#### Scenario: A newer run fails after an older run passed
- **WHEN** the head commit has a passed run of Fail-to-Pass Check and a newer failed run of it
- **THEN** `read_check_runs` keeps only the failed run, and the checks do not pass

#### Scenario: A newer run still runs
- **WHEN** a check has a passed run and a newer run that still runs
- **THEN** the check is pending

#### Scenario: Two apps report a check of one name
- **WHEN** one app reports a failed run of a check, and another app reports a newer passed run of a check with the same name
- **THEN** both runs stay, and the checks do not pass

#### Scenario: A named check keeps its passed run over a newer skipped run
- **WHEN** the head commit has a passed run of Fail-to-Pass Check and a newer skipped run of it, and the caller names Fail-to-Pass Check
- **THEN** `read_check_runs` keeps the passed run of Fail-to-Pass Check and no skipped run of it

#### Scenario: A newer skipped run of an unnamed check stays
- **WHEN** the head commit has a passed run of Lint and a newer skipped run of it, and the caller names only Fail-to-Pass Check
- **THEN** `read_check_runs` keeps the skipped run of Lint and no passed run of it

### Requirement: check-readiness reports a repository with no CI

`devops pr check-readiness` SHALL exit 0 with the no-CI advisory when gh answers
`no checks reported`, the rules of the base branch require no check, and no other blocker applies.

#### Scenario: check-readiness on a repository with no CI

- **WHEN** a test runs `devops pr check-readiness` for a pull request whose head reports no check
  and whose base branch rules require no check
- **THEN** the test asserts exit code 0 and that the output contains the no-CI advisory

### Requirement: pr monitor does not wait for a repository with no CI

`devops pr monitor` SHALL settle on its first poll when gh answers `no checks reported`, the rules
of the base branch require no check, and no other blocker applies.

#### Scenario: pr monitor on a repository with no CI

- **WHEN** a test runs `devops pr monitor` with a fake clock for a pull request whose head
  reports no check and whose base branch rules require no check
- **THEN** the test asserts exit code 0 and that the monitor made no sleep call

### Requirement: pr monitor stops on a conflict before pending checks

`devops pr monitor` SHALL report a merge conflict and stop before it waits on the pending
no-checks stand-in.

#### Scenario: Conflict with no checks

- **WHEN** a test gives the verdict a `mergeable_state` of `dirty` and no check runs
- **THEN** the output names the merge conflict and the monitor made no sleep call

### Requirement: Stage plan title wins a collision
When `implement.pr` and `stage.pr` hold the same pull request number, `kind_of` SHALL return `DraftKind.STAGE_PLAN` if `is_plan_title_prefix(title, has_spec_scope=has_spec_scope)` holds (`docs(spec): plan` for scoped repositories, `docs: plan` when `has_spec_scope=False`, or legacy `docs(openspec): plan`).

#### Scenario: Colliding plan title
- **WHEN** `kind_of` receives an item whose `implement.pr` and `stage.pr` equal the pull request and a title that starts with `docs(spec): plan` or legacy `docs(openspec): plan`
- **THEN** it returns `DraftKind.STAGE_PLAN`.

#### Scenario: Colliding plan title without spec scope
- **WHEN** `kind_of` receives an item whose `implement.pr` and `stage.pr` equal the pull request, the title `docs: plan #166 add the plan`, and `has_spec_scope=False`
- **THEN** it returns `DraftKind.STAGE_PLAN`.

### Requirement: Implement title keeps a collision as implement
When `implement.pr` and `stage.pr` hold the same pull request number, `kind_of` SHALL return `DraftKind.IMPLEMENT` if the title does not satisfy `is_plan_title_prefix(title, has_spec_scope=has_spec_scope)`.

#### Scenario: Colliding implement title
- **WHEN** `kind_of` receives an item whose `implement.pr` and `stage.pr` equal the pull request and a title that starts with `fix(roadmap): keep the last comment`
- **THEN** it returns `DraftKind.IMPLEMENT`.

#### Scenario: Colliding with no title
- **WHEN** `kind_of` receives an item whose `implement.pr` and `stage.pr` equal the pull request and no title is given
- **THEN** it returns `DraftKind.IMPLEMENT`.

#### Scenario: Unscoped title in a scoped repository
- **WHEN** `kind_of` receives `docs: plan #166 add the plan` with `has_spec_scope=True`
- **THEN** it returns `DraftKind.IMPLEMENT`.

### Requirement: Read draft preserves stage plan classification
`read_draft` SHALL determine `has_spec_scope` from `.github/labels.yml` on the base ref and pass it to `kind_of`, classifying matching colliding pull requests (including `docs: plan` when `scope/spec` is absent) as `DraftKind.STAGE_PLAN`.

#### Scenario: Read draft for a colliding plan
- **WHEN** `read_draft` runs for a pull request whose title starts with `docs(spec): plan` and whose number both records hold
- **THEN** the returned `Draft.kind` is `DraftKind.STAGE_PLAN`.

#### Scenario: Read draft for a colliding plan without spec scope
- **WHEN** `read_draft` runs for a pull request titled `docs: plan #166 add the plan` in a store whose `.github/labels.yml` omits `scope/spec`
- **THEN** the returned `Draft.kind` is `DraftKind.STAGE_PLAN`.

### Requirement: A payload with no head commit fails closed
`assess_merge_readiness` SHALL hold a `checks_unread` blocker when the pull request payload gives no head commit SHA, and SHALL NOT report the pull request ready. `devops pr monitor` SHALL report such a poll as not ready, with `checks_failed` set and exit code 1.

#### Scenario: Payload with no head SHA
- **WHEN** the payload of the pull request holds no `head.sha`
- **THEN** the verdict holds `BlockerKind.CHECKS_UNREAD`, `is_ready` is False, and the first blocker text starts with `PR #<n> check verification failed closed:`

#### Scenario: Monitor poll with no head SHA
- **WHEN** `get_pr_monitoring_status` reads a pull request payload with no `head.sha`
- **THEN** the status holds `checks_failed` True and a non-empty `blockers`, and the settled result holds `success` False and `exit_code` 1

### Requirement: The verdict reads the checks with gh pr checks

The merge-readiness verdict SHALL read the checks of the pull request with
`gh pr checks <number> --repo <owner>/<name> --json name,state,bucket,workflow,link`, and SHALL
judge each check that gh lists with the bucket that gh gives. The gh answer `no checks reported`
SHALL read as the pending stand-in `no checks reported`. Each other failed read SHALL be one
`BlockerKind.CHECKS_UNREAD` blocker that names the cause.

#### Scenario: A failed check

- **WHEN** gh lists CodeQL in the bucket `fail` and CI in the bucket `pass`
- **THEN** the verdict holds the one blocker "PR #335 has 1 failing check(s): CodeQL." and sends
  `gh pr checks 335 --repo dan-petty/devops-cli --json name,state,bucket,workflow,link`

#### Scenario: gh cannot read the checks

- **WHEN** `gh pr checks` exits 1 with `HTTP 502` on stderr
- **THEN** the verdict holds one `BlockerKind.CHECKS_UNREAD` blocker that names `HTTP 502`

#### Scenario: A cancelled check

- **WHEN** gh lists zizmor in the bucket `cancel` and audit in the bucket `fail`
- **THEN** the verdict holds the one blocker "PR #335 has 2 failing check(s): audit, zizmor."

#### Scenario: gh prints no list

- **WHEN** `gh pr checks` exits 0 and prints a JSON object
- **THEN** the verdict holds one `BlockerKind.CHECKS_UNREAD` blocker

### Requirement: pr ready waits for checks that the base branch requires

When gh answers `no checks reported` and the rules of the base branch hold a
`required_status_checks` rule, the verdict SHALL keep the pending stand-in, and `devops pr ready`
of a draft SHALL exit 8 and mark nothing. A read of the rules that fails SHALL keep the pending stand-in too.

#### Scenario: Required checks that have not started

- **WHEN** the pull request is a draft, gh answers `no checks reported` and the rules of `main` require the check CI
- **THEN** `pr ready` exits 8 and marks nothing

#### Scenario: The rules cannot be read

- **WHEN** the pull request is a draft, gh answers `no checks reported` and GitHub answers the read of the rules of `main`
  with HTTP 403
- **THEN** `pr ready` exits 8 and marks nothing

### Requirement: Readiness completes a truncated compare from local three-dot diff
When the GitHub compare response holds `CONST_GITHUB_COMPARE_FILES_LIMIT` files, readiness SHALL complete the changed file list using `git diff --name-status -z --find-renames <merge-base>...<head> --` at the compare response's merge base, and MUST NOT request `/pulls/<number>/files`.

#### Scenario: 503 changed files at the compare merge base
- **WHEN** GitHub's compare returns 300 files with merge base `abc123` and local three-dot diff outputs 503 files whose last entry adds the issue's archived change folder
- **THEN** readiness runs `git diff --name-status -z --find-renames abc123...<head> --`, judges all 503 files without requesting `/pulls/<number>/files`, and reports no truncation or missing archive blocker

### Requirement: Unreadable local diff preserves truncation blocker
When GitHub's compare holds 300 files and the local three-dot diff fails or yields no file, readiness SHALL keep the 300-file truncation blocker and MUST NOT report the change folder as absent.

#### Scenario: Local diff fails when head is not checked out
- **WHEN** GitHub's compare holds 300 files and the local three-dot `git diff` exits non-zero with no output
- **THEN** the verdict contains the 300-file truncation blocker and contains no missing change-folder blocker

### Requirement: Git diff statuses match GitHub file statuses
Local diff completion SHALL convert git status `deleted` to `removed` and preserve each rename's old path in `previous_filename`.

#### Scenario: Deleted active change folder and added archive folder
- **WHEN** the three-dot diff reports `D openspec/changes/1234-a-change/proposal.md` and `A openspec/changes/archive/2026-11-28-1234-a-change/proposal.md`
- **THEN** the first file gets status `removed`, the second gets status `added`, and readiness accepts the archived change folder

### Requirement: Failed-check hint uses devops gh
The failed-check hint SHALL print `devops gh run view --log-failed <run_id>` and SHALL NOT print a bare `gh run view` command.

#### Scenario: Monitor reports a failed check
- **WHEN** `devops pr monitor` exits with a failed check and no known run id
- **THEN** the warning line equals `Inspect failed job logs via: devops gh run view --log-failed <run_id>`

### Requirement: Check-readiness hint uses devops gh
The check-readiness failed-check hint SHALL name `devops gh run view` and SHALL NOT name bare `gh run view`.

#### Scenario: Check-readiness reports a failed check
- **WHEN** `devops pr check-readiness` reports a failed check
- **THEN** the warning output contains `devops gh run view --log-failed <run_id>` and no line starts with `Inspect failed job logs via: gh run view`

### Requirement: Catalog message holds the hint
The failed-check hint SHALL be defined in `MESSAGES.pr.failed_check_log_hint` and formatted with `{run_id}`.

#### Scenario: Catalog formatting
- **WHEN** the failed-check hint is rendered with `run_id="<run_id>"`
- **THEN** the formatted string equals `MESSAGES.pr.failed_check_log_hint.format(run_id="<run_id>")`

### Requirement: Readiness judges no form of a delivery body

`devops pr check-readiness` SHALL add no blocker for the form of the title or of the body of a delivery, apart from a line of the final paragraph of the body that starts with `Refs #`. The item rules SHALL still hold the one closing issue of the pull request and its archived change.

#### Scenario: A short body

- **WHEN** the body of a delivery is `x` and nothing else blocks the pull request
- **THEN** the verdict holds no blocker

#### Scenario: A short body with a Refs footer

- **WHEN** the body of a delivery is `x` followed by the final paragraph `Refs #123`, and nothing else blocks the pull request
- **THEN** the verdict holds the one `Refs #` blocker and no other blocker of the form of the body

### Requirement: pr monitor counts failed reads with tenacity
`devops pr monitor` SHALL read the status of the pull request in a tenacity `Retrying` on `StopAfterDelay` and `stop_after_attempt`. A failed read SHALL print `MESSAGES.pr.monitor_read_failed` with its attempt number and the limit of 3, wait one poll interval on the clock seam, and read again. The third failed read in a row, or a failed read after the timeout, SHALL raise the last error. A good read SHALL start the count again.

#### Scenario: Two failed reads, then a good one
- **WHEN** the first two reads of the pull request fail with a server error and the third gives a merged pull request, with an interval of 60 s
- **THEN** the monitor prints "1 of 3" and "2 of 3", records two waits of 60 s and exits 0

#### Scenario: Three failed reads in a row
- **WHEN** each read of the pull request fails with a server error
- **THEN** the monitor makes 3 reads, records two waits of 60 s and exits with the last error

#### Scenario: A read fails at the deadline
- **WHEN** a read fails after the timeout of the monitor has passed
- **THEN** the monitor raises the error at once and prints no warning before it

### Requirement: What counts as an unfinished step before the merge

An unfinished step SHALL be an unticked checkbox, a plain item that starts `Pending` and holds a colon, or a plain item of the section list with no checkbox. A heading SHALL name a step before the merge when it holds `before the merge` or `pre-merge`, in any case, at any level. The gate SHALL read the archived path of a change folder that the pull request archives.

#### Scenario: A pending item before the merge

- **WHEN** the section `## Agent step before the merge` holds the plain bullet `- Pending a person: move the volume of the database` and every checkbox of the section is ticked
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker whose text holds `Pending a person: move the volume of the database`

#### Scenario: A numbered step with no checkbox

- **WHEN** the section `## Agent step before the merge` holds the numbered items `1. Confirm a completed backup.` and `2. Run the runbook.`, and the file has no other task
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker whose text holds both items

#### Scenario: A note under a ticked step

- **WHEN** the section holds the ticked step `1. [x] Run the live move` with the nested bullet `- Verification: the pod runs on a worker`
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: A complete section

- **WHEN** every checkbox of the section is ticked and the section holds no pending item
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: The archived change folder

- **WHEN** the pull request removes `openspec/changes/8585-hold-a-merge-until-its-pre/tasks.md` and adds `openspec/changes/archive/2026-12-05-8585-hold-a-merge-until-its-pre/tasks.md`, whose section names a step before the merge and holds an unticked task
- **THEN** the verdict reads the archived path and holds one `BlockerKind.PRE_MERGE` blocker whose text holds that task

### Requirement: A tasks.md that cannot be read blocks the verdict

`devops pr check-readiness` SHALL add one `BlockerKind.PRE_MERGE` blocker that names the path and the error when GitHub answers the read of the `tasks.md` of a change folder with an error.

#### Scenario: The read of the tasks.md fails

- **WHEN** GitHub answers the read of the `tasks.md` of the change with an error
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker that names the path and the error

### Requirement: Stage plan title wins when implement.pr names a stage-plan pull request
`kind_of` SHALL return `DraftKind.STAGE_PLAN` when `implement.pr` equals the pull request number and the pull request title starts with a plan prefix (`docs(spec): plan`, `docs: plan` when `has_spec_scope` is false, or legacy `docs(openspec): plan`).

#### Scenario: Stage plan title wins without stage.pr
- **WHEN** `implement.pr` equals the pull request number, `stage.pr` does not match, and the pull request title starts with `docs(spec): plan`
- **THEN** `kind_of` returns `DraftKind.STAGE_PLAN`

### Requirement: Implement job writes no implement.pr on a stage-plan pull request
`prepare_implement`, `RunReport.stop`, and `RunReport.end_drafted` SHALL NOT write `implement.pr` to the item record while the target pull request carries a stage-plan title.

#### Scenario: Prepared or stopped run keeps implement.pr unset
- **WHEN** an implement run prepares or stops against an open pull request whose title starts with `docs(spec): plan`
- **THEN** the item record leaves `implement.pr` unset

### Requirement: Readiness refuses a Refs footer line

`devops pr check-readiness` SHALL add one `BlockerKind.GROUNDING` blocker for each line of the final paragraph of the body of a plan or a delivery pull request that `refs_footer_problems` names, and the exit status SHALL be 1. For a draft with no earlier answer, such as a running check, `devops pr ready` SHALL name each such blocker, exit 1 and keep the draft, and `devops pr monitor` SHALL exit 2 with it.

#### Scenario: A delivery whose body ends with a Refs footer

- **WHEN** `devops pr check-readiness` judges a pull request whose body ends with the line `Refs #123`, and nothing else blocks it
- **THEN** the exit status is 1, and the output holds the line `Refs #123` and the closing reference that release-please writes from it

#### Scenario: A Refs line in an earlier paragraph

- **WHEN** the body of the pull request holds the line `Refs #123` in a paragraph above its final paragraph, and nothing else blocks it
- **THEN** the exit status is 0 and the output holds the success line of the pull request

#### Scenario: A plan whose body ends with a Refs footer

- **WHEN** the title of the pull request is a plan title and the final paragraph of its body holds the line `Refs #123`
- **THEN** the verdict holds one blocker that names `Refs #123`

### Requirement: Read-only merge-check command
`devops pr merge-check` SHALL print one `PASS` or `FAIL` line for each criterion (`open_not_draft`, `merge_state`, `checks`, `threads`, `readiness`, `active_jobs`, `title_length`, and `review_lenses`), then one line that starts with `lenses:`. It SHALL send no write to GitHub, reuse the shared readiness helper of `devops pr check-readiness` without a second `reviewThreads`, check-rollup or review-record query, and exit 0 only when every criterion passes.

#### Scenario: Every criterion passes with read-only calls
- **WHEN** `devops pr merge-check 42` runs on an open, non-draft pull request with `mergeable_state` `clean`, passing checks, zero unresolved threads, no readiness blocker, no `RUNNING` cluster Job for its closing or planned item, a title first line of at most 72 characters, and clean review records from two lenses on the head commit
- **THEN** the command exits 0, prints one `PASS` line per criterion and the line `lenses: devsecops=1 qa=1`, and sends only read requests to GitHub

#### Scenario: Head behind main fails merge_state
- **WHEN** the pull request payload gives `mergeable_state` `behind`
- **THEN** `devops pr merge-check` exits 1 and prints a `FAIL merge_state` line naming `behind`

#### Scenario: Unresolved review thread fails with one query
- **WHEN** the review-thread query returns one unresolved thread
- **THEN** `devops pr merge-check` exits 1, names the unresolved thread in `FAIL threads`, and sends only one `reviewThreads` query

#### Scenario: Active cluster Job or unreadable Job list fails closed
- **WHEN** `ClusterJobs.list_jobs` returns a `RUNNING` Job for a closing or planned item, or raises `ClusterJobError`
- **THEN** `devops pr merge-check` exits 1 and prints `FAIL active_jobs` naming the running Job or stating that the Job criterion cannot be checked

#### Scenario: Readiness blocker and title length limit
- **WHEN** `draft_readiness` refuses the pull request or the first line of the title exceeds 72 characters
- **THEN** `devops pr merge-check` exits 1 and prints `FAIL readiness` naming `readiness` or `FAIL title_length` stating the character length

### Requirement: defect-verdict-fails-merge
The merge check SHALL fail when the latest review record on the head commit holds a defect verdict.

#### Scenario: open defect on the head
- **WHEN** the review records of the head commit hold a record with the verdict `defects` and no record on that head has a later last-write time
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect` that names the head commit, and `is_ready` is False

### Requirement: later-record-clears-defect
A later review record on the same head commit SHALL clear the defect verdict.

#### Scenario: clean record written after the defect record
- **WHEN** a record on the head commit with the verdict `clean` holds a later last-write time than the record with the verdict `defects`
- **THEN** `assess_merge_readiness` returns no blocker of kind `defect` and its defect state reads `clear`

### Requirement: older-head-does-not-clear
A record on an older head commit SHALL NOT clear a defect verdict on the head commit.

#### Scenario: clean record on an older head
- **WHEN** the head commit holds a record with the verdict `defects` and an older head commit holds a record with the verdict `clean` and a later last-write time
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect` and its defect state reads `open`

### Requirement: equal-time-fails-closed
The merge check SHALL fail closed when a defect record and a clean record on the head commit hold the same last-write time.

#### Scenario: equal last-write time
- **WHEN** a record with the verdict `defects` and a record with the verdict `clean` on the head commit hold the same last-write time
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect` and its defect state reads `open`

### Requirement: edited-record-decides
The merge check SHALL order the records on the head commit by their last-write time.

#### Scenario: a defect record edited after a clean record
- **WHEN** author A records `defects`, author B records `clean`, and author A then edits its record on the same head with no change of verdict
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect`, because the edited record holds the latest `updated_at`

### Requirement: defect-state-line
The merge check SHALL print the defect state on its own line.

#### Scenario: print the defect state
- **WHEN** `devops pr check-readiness 42` prints its result
- **THEN** its output holds exactly one line that starts with `Defect:`, and that line gives `open` or `clear`

### Requirement: unread-records-fail-closed
The merge check SHALL fail when it cannot read the review records of the head commit.

#### Scenario: unread comment list
- **WHEN** the read of the review records raises an error
- **THEN** `assess_merge_readiness` returns a blocker of kind `defect_unread` that names the read error, the run exits 1, and the output holds no line that starts with `Defect:`

### Requirement: review-records-read-once
The merge check SHALL take the review records of the head commit from the readiness verdict, which reads them once with `read_pr_review_records`, and SHALL send no second request for them.

#### Scenario: one read of the comments
- **WHEN** `devops pr merge-check 42` runs on a pull request with review records on its head commit
- **THEN** GitHub receives one `GET` of the issue comments of the pull request, and the criterion `review_lenses` and the line `lenses:` use the summary of that read

### Requirement: two-distinct-clean-lenses-pass
The merge check SHALL pass the criterion `review_lenses` only when the summary of the head commit has a `clean_lens_count` of 2 or more.

#### Scenario: distinct lenses pass
- **WHEN** the head commit has a clean review record of the lens `devsecops` and a clean review record of the lens `qa`
- **THEN** `review_lenses` passes, and its detail names `devsecops` and `qa`

### Requirement: same-lens-fails
The merge check SHALL fail the criterion `review_lenses` when the head commit has two clean review records of one lens and no other clean lens, and the detail SHALL name that lens.

#### Scenario: duplicate lens fails
- **WHEN** the head commit has two clean review records of the lens `devsecops` and no other clean record
- **THEN** `review_lenses` fails and its detail contains `devsecops`

### Requirement: fewer-than-two-lenses-fail
The merge check SHALL fail the criterion `review_lenses` when the head commit has fewer than 2 clean lenses.

#### Scenario: no clean record fails
- **WHEN** the head commit has no clean review record, or only a record with the verdict `defects`
- **THEN** `review_lenses` fails, its detail states `0 clean lenses`, and the merge check line is `lenses: none`

### Requirement: stale-record-excluded
A clean review record of an older commit SHALL NOT count for the criterion `review_lenses` or for the line `lenses:`.

#### Scenario: stale record not counted
- **WHEN** the head commit has one clean record of the lens `qa` and an older commit has one clean record of the lens `devsecops`
- **THEN** `review_lenses` fails and the merge check line is `lenses: qa=1`

### Requirement: lenses-line-printed
The merge check SHALL print one line that starts with `lenses:` after its criterion lines. The line lists each clean lens of the head commit with the number of its clean records, sorted by the name of the lens, or `none` when the head commit has no clean record.

#### Scenario: lenses line format
- **WHEN** the head commit has one clean record of the lens `devsecops`, one `defects` record of the lens `devsecops` from another login, and one clean record of the lens `qa`
- **THEN** `devops pr merge-check` prints the line `lenses: devsecops=1 qa=1`

### Requirement: lens-read-failure-fails-closed
The merge check SHALL fail the criterion `review_lenses` with `read_error` set, and SHALL print the line `lenses: unknown`, when the readiness verdict holds no review-record summary.

#### Scenario: unread review records
- **WHEN** the read of the review records raises a GitHub error
- **THEN** `review_lenses` fails with `read_error` true, the line is `lenses: unknown`, and `only_read_errors` is true when every other failed criterion is also a read error

### Requirement: The verdict names a required code scanning tool with no result on the head
When the rules of the base branch hold a `code_scanning` rule, the merge-readiness verdict SHALL read the check runs of the head and SHALL add one blocker for each tool of `code_scanning_tools` that holds no check run of the app `github-advanced-security` on the head. Each blocker SHALL name the tool and SHALL give the fix: push a new head, with an empty commit or an amended commit, to start the run.

#### Scenario: A required tool with no result on the head
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, and a test calls `devops pr monitor <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and says to push a new head, with an empty commit or an amended commit, to start the run

#### Scenario: check-readiness names the same blocker
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, and a test calls `devops pr check-readiness <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and the command exits 1

#### Scenario: A head with a result of the tool
- **WHEN** the check runs of the head hold a `CodeQL` check run of the app `github-advanced-security`
- **THEN** the verdict adds no code scanning blocker

#### Scenario: A result check that has not passed
- **WHEN** the check runs of the head hold a `CodeQL` check run of the app `github-advanced-security` with the conclusion `failure`
- **THEN** the verdict adds no code scanning blocker, and the check verdict names the failed check

#### Scenario: The rules hold no code scanning rule
- **WHEN** the rules of the base branch hold no `code_scanning` rule
- **THEN** the verdict reads no check run for code scanning and adds no code scanning blocker

### Requirement: A failed read of the head check runs blocks the verdict
A read of the check runs of the head that fails SHALL add a blocker that names the failed read and SHALL add no blocker that names a tool. The monitor SHALL exit 1 for that blocker, as it does for a check read that fails.

#### Scenario: The read of the head check runs fails
- **WHEN** the rules of the base branch hold a `code_scanning` rule and the read of the check runs of the head fails
- **THEN** the verdict adds a blocker that names the failed read, no blocker names a tool, and `devops pr monitor <n>` exits 1

### Requirement: The code scanning judge names no tool when the rules cannot be read
A read of the rules of the base branch that fails SHALL add no code scanning blocker, since the failed read names no tool. The check and review paths SHALL keep their own blockers that fail closed.

#### Scenario: The read of the rules fails
- **WHEN** the read of the rules of the base branch fails and the head holds no check of a code scanning tool
- **THEN** the verdict adds no code scanning blocker and reads no check run for code scanning

### Requirement: pr ready names an absent code scanning result
When no earlier answer ends the command, such as a running check or a check read that fails, `devops pr ready` SHALL name each required code scanning tool that has no result on the head as a blocker, SHALL exit 1 and SHALL NOT mark a draft ready. The rule is the same for a pull request that is already ready.

#### Scenario: The ready command on a draft with no result of a required code scanning tool
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, each check of the head passed, the pull request is a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and gives the same fix as the monitor, and the pull request stays a draft

#### Scenario: The ready command on a pull request that is already ready
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, no check of the head has the bucket `pending`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker and the command exits 1

### Requirement: pr ready exits 8 while a check of an already ready pull request runs
`devops pr ready` SHALL read the checks of the head of a pull request that is already ready before it reads the code scanning blockers. While a check of the head has the bucket `pending`, the command SHALL name the running check, SHALL exit 8 and SHALL print no code scanning blocker, also when another check of the head failed. A head that reports no check SHALL keep the code scanning answer: exit 1 with each code scanning blocker, else exit 0.

#### Scenario: The ready command on an already ready pull request with a running check and a code scanning rule
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, `gh pr checks` reports the check `Analyze (python)` with the bucket `pending`, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output says `A check runs: Analyze (python).`, the command exits 8, and the output holds neither `no code scanning result` nor `Push a new head`

#### Scenario: The ready command on an already ready pull request with a running check and a failed check
- **WHEN** `gh pr checks` reports the check `Lint` with the bucket `fail` and the check `Analyze (python)` with the bucket `pending`, the rules of the base branch hold a `code_scanning` rule for the tool CodeQL that has no result on the head, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output says `A check runs: Analyze (python).`, the command exits 8, and the output holds no `Push a new head`

#### Scenario: The ready command on an already ready pull request that reports no check
- **WHEN** the rules of the base branch hold a `code_scanning` rule for the tool CodeQL, the check runs of the head hold no `CodeQL` check run of the app `github-advanced-security`, `gh pr checks` answers that the head reports no check, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output names the absent result of CodeQL as a blocker, and the command exits 1

### Requirement: pr ready names a failed check read of an already ready pull request
When the read of the checks of an already ready pull request fails, `devops pr ready` SHALL name the reason of the failed read, SHALL exit 1 and SHALL print no code scanning blocker.

#### Scenario: The ready command on an already ready pull request whose checks cannot be read
- **WHEN** `gh pr checks` fails with `HTTP 502: Bad Gateway`, the rules of the base branch hold a `code_scanning` rule for the tool CodeQL that has no result on the head, the pull request is not a draft, and a test calls `devops pr ready <n>`
- **THEN** the output holds `HTTP 502: Bad Gateway`, the command exits 1, and the output holds no `Push a new head`

### Requirement: pr ready waits for no check of a merged pull request
For a merged pull request that is not a draft, `devops pr ready` SHALL read no check of the head and SHALL exit 0.

#### Scenario: The ready command on a merged pull request with a running check
- **WHEN** the pull request is merged, `gh pr checks` reports a check with the bucket `pending`, and a test calls `devops pr ready <n>`
- **THEN** the command exits 0 and names no running check

### Requirement: The verdict gives the exit codes of the monitor and of pr ready on a draft
`devops pr monitor` SHALL judge a pull request through the merge-readiness verdict. For a draft, `devops pr ready` SHALL ask `draft_readiness` first and then read the verdict, and the first answer SHALL end the command: exit 1 for a refusal, such as a failed or an unread check, exit 8 while a check runs, then exit 1 for the blockers of the verdict. When the only blocker is a mergeability that GitHub still computes, it SHALL exit 8. The GitHub state `blocked` SHALL only be a warning.

#### Scenario: The exit codes
- **WHEN** the pull request is ready, has a running check, a failed check, unread checks, an unresolved review thread, or is a draft, and `pr ready` reads it as a draft
- **THEN** `pr ready` exits 0, 8, 1, 1, 1 and 0, and `pr monitor` exits 0, 3, 1, 1, 2 and 2

#### Scenario: GitHub still computes the mergeability of a draft
- **WHEN** a draft has passing checks, GitHub gives `mergeable: null` and `mergeable_state: unknown`, and nothing else blocks
- **THEN** `pr ready` says that the mergeability is not known yet, exits 8, and the pull request stays a draft

#### Scenario: A missing priority label stops pr ready
- **WHEN** a draft pull request with passing checks closes an issue that holds no `priority/*` label
- **THEN** `pr ready` names the blocker, exits 1, and the pull request stays a draft

### Requirement: An unfinished step before the merge blocks the merge and pr ready

`devops pr check-readiness` SHALL add one `BlockerKind.PRE_MERGE` blocker for each change folder of the pull request whose `tasks.md` holds an unfinished step in a section whose heading names a step before the merge, and the blocker SHALL name each such step. A plan pull request SHALL get none. For a draft with no earlier answer, such as a running check, `devops pr ready` SHALL name each such blocker, exit 1 and keep the draft, and `devops pr monitor` SHALL exit 2 with it.

#### Scenario: An unticked task before the merge

- **WHEN** `devops pr check-readiness` judges a pull request whose change holds the section `## Agent step before the merge` with the unticked task `- [ ] Run the live move`, and nothing else blocks
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker whose text holds `Run the live move`, and `is_ready` is false

#### Scenario: Two change folders

- **WHEN** the pull request changes one change folder whose `tasks.md` holds the unfinished step `Run the live move` before the merge and another change folder whose `tasks.md` holds no unfinished step
- **THEN** the verdict holds one `BlockerKind.PRE_MERGE` blocker, whose text holds `Run the live move` and no step of the second change folder

#### Scenario: A change with no such heading

- **WHEN** the `tasks.md` of the change holds no heading that names a step before the merge, and one task of another section is unticked
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: A plan pull request

- **WHEN** `devops pr check-readiness` judges a pull request whose title is `docs(spec): plan #8585 hold a merge until its pre-merge step runs` and whose change holds an unfinished step before the merge
- **THEN** the verdict holds no `BlockerKind.PRE_MERGE` blocker

#### Scenario: pr ready names the step and keeps the draft

- **WHEN** `devops pr ready` runs on a draft that is not the delivery of an implement Job, whose change holds an unfinished step before the merge, with passing checks
- **THEN** the command names the step, exits 1, and the pull request stays a draft

#### Scenario: The monitor exits 2

- **WHEN** `devops pr monitor` reads a pull request whose change holds an unfinished step before the merge, with no check running and no other blocker
- **THEN** the monitor exits 2 and names the step
