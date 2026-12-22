# pr-monitor Specification

## Purpose
The pull-request monitor polls one pull request until its checks and reviews settle or the watch times out, and it rides out a slow GitHub read.

## Requirements

### Requirement: A failed read does not end the watch
`monitor_pr` SHALL count a failed read of the pull request as a poll with no new data, print a warning, and poll again at its interval. It SHALL stop with the last error only after three failed reads in a row, or when its timeout passes.

#### Scenario: One failed read
- **WHEN** a poll raises `GitHubOperationError` and the next poll returns a terminal status
- **THEN** the monitor returns that result and prints a warning that names the failure

#### Scenario: Three failed reads in a row
- **WHEN** three polls in a row raise `GitHubOperationError`
- **THEN** the monitor raises the last error

### Requirement: Empty check runs report pending
When a poll of a pull request reads zero check runs on a checked head, the monitor SHALL report the check status as pending rather than ready.

#### Scenario: Zero check runs on poll
- **WHEN** a pull request is polled and reports zero check runs
- **THEN** the verdict is PENDING

### Requirement: Unified pull request verdict
The watch step SHALL provide a single pure verdict function that returns PENDING, READY, FAILED, CONFLICT, BEHIND, THREADS, MERGED, CLOSED, or HEAD_MOVED.

#### Scenario: Skip CI commit message
- **WHEN** a pull request head commit message contains `[skip ci]`
- **THEN** the verdict function returns no verdict

#### Scenario: State outcomes table
- **WHEN** a pull request is in a given state
- **THEN** the verdict function returns the expected verdict enum

### Requirement: One mark-ready wrapper
The ready step SHALL be the single wrapper executing `gh pr ready`. It SHALL ask `draft_readiness` before it sends `gh pr ready`, and it SHALL verify that the remote head commit matches the expected head before transitioning.

#### Scenario: Head matches expected head
- **WHEN** `draft_readiness` answers ready and the remote pull request head SHA equals the expected head SHA
- **THEN** `mark_ready` transitions the draft to ready

### Requirement: The wrapper sends nothing that draft readiness refuses
`mark_ready` SHALL judge the draft that its caller gives, or, when the caller gives none, the draft that `read_ready_draft` reads with the check runs of the head. When `draft_readiness` does not answer ready, it SHALL raise an error with the reason and SHALL send no `gh pr ready`. Only the `--force` of a person SHALL skip the decision.

#### Scenario: An implement draft with an unticked task group
- **WHEN** a caller gives an implement draft with a task that is not ticked
- **THEN** `mark_ready` raises an error that counts the unticked tasks and sends no `gh pr ready`

#### Scenario: A caller with no draft
- **WHEN** a caller gives no draft for a green implement pull request with a task that is not ticked
- **THEN** `mark_ready` reads the pull request, the check runs of its head and its change, raises an error that counts the unticked tasks, and sends no `gh pr ready`

#### Scenario: The force of a person
- **WHEN** a person passes `--force`
- **THEN** `mark_ready` sends `gh pr ready` with no decision

### Requirement: Named default timeout
The project SHALL define `DEFAULT_PR_MONITOR_TIMEOUT_SECONDS` as `600` in `src/devops_cli/config/defaults.py`.

#### Scenario: Constant holds 600 seconds
- **WHEN** a unit test imports `DEFAULT_PR_MONITOR_TIMEOUT_SECONDS` from `devops_cli.config.defaults`
- **THEN** the value equals `600`

### Requirement: Monitor uses the default timeout
`monitor_pr_command`, `monitor_pr`, and `plan_pr_monitor` SHALL use `DEFAULT_PR_MONITOR_TIMEOUT_SECONDS` (`600`) as the default of `timeout` / `--timeout`.

#### Scenario: Command default matches the constant
- **WHEN** a unit test inspects the default of the `timeout` parameter of `monitor_pr_command`
- **THEN** the default equals `DEFAULT_PR_MONITOR_TIMEOUT_SECONDS` (`600`)

### Requirement: Explicit timeout override
`devops pr monitor` SHALL keep an explicit `--timeout` value instead of the default.

#### Scenario: Explicit timeout is kept
- **WHEN** a test builds or runs the dry-run plan of `devops pr monitor 42 -R owner/repo --timeout 42 --dry-run`
- **THEN** the planned monitor request reports `up to 42s` instead of `600s`

### Requirement: The roadmap step watch reads once
`devops roadmap step watch` SHALL read the pull request and its check runs one time and print one verdict as one JSON line. It SHALL NOT wait, and it SHALL NOT read the pull request again. A failed read SHALL stop the step with exit code 1. The step SHALL take only the options `--repo`, `--pull`, `--head` and `--dry-run`.

#### Scenario: A check still runs
- **WHEN** the step reads a pull request whose check run has the status `in_progress`
- **THEN** the step gives the verdict PENDING after one read of the pull request, with no wait

#### Scenario: The read fails
- **WHEN** GitHub has no pull request with the number that the step reads
- **THEN** the step prints "Could not watch PR #<n>" and exits with code 1, after one read and no wait

#### Scenario: A poll option
- **WHEN** a call of the step gives `--interval`
- **THEN** the step stops with a usage error and exit code 2

### Requirement: The monitor accepts --allow-draft

`devops pr monitor` SHALL accept `--allow-draft`, and with it SHALL pass `ReadinessOptions(allow_draft=True)` to `assess_merge_readiness`, so a draft is a warning and not a blocker. Without the option, a draft SHALL remain a blocker.

#### Scenario: A green draft with the flag

- **WHEN** a draft pull request with green checks and an approval runs `devops pr monitor --allow-draft`
- **THEN** the command exits 0

#### Scenario: A green draft without the flag

- **WHEN** the same approved draft pull request runs `devops pr monitor` without `--allow-draft`
- **THEN** the command exits 2

#### Scenario: An unreviewed draft with the flag

- **WHEN** a draft pull request with green checks and no approval runs `devops pr monitor --allow-draft`
- **THEN** the command exits 2 and names the blocker "requires review approval"

#### Scenario: An unreviewed draft with the flag and no review gate

- **WHEN** the same draft runs `devops pr monitor --allow-draft --no-require-reviews`
- **THEN** the command exits 0

### Requirement: The monitor exits with a verdict code

`devops pr monitor` SHALL exit 0 when the pull request is ready or merged. It SHALL exit 1 for a failed or unread check, 2 for another blocker or a closed pull request, and 3 when the timeout passes. A non-zero exit SHALL be a verdict exit, not a command error.

#### Scenario: A blocker exits 2

- **WHEN** a pull request has a blocker other than a failed check
- **THEN** `devops pr monitor` exits 2

#### Scenario: A blocker in a structured format exits 2 with the verdict status

- **WHEN** a pull request has a blocker and `devops pr monitor --format json` runs
- **THEN** the command exits 2, and `devops_cli_command_total` has one point with the `status` `verdict`

#### Scenario: A timeout exits 3

- **WHEN** a check still runs when the timeout passes
- **THEN** `devops pr monitor` exits 3

### Requirement: Review gate requires two distinct clean reviews on the head SHA
`resolve_review_decision` SHALL require at least `CONST_PR_REQUIRED_CLEAN_REVIEWS` (2) distinct reviewers whose latest review state is `APPROVED` targeting `head_sha`, SHALL ignore reviews on older commits, SHALL count each reviewer at most once, and SHALL return `REVIEW_REQUIRED` when `head_sha` is empty.

#### Scenario: One clean review fails and two distinct clean reviews pass
- **WHEN** `resolve_review_decision` receives one `APPROVED` review on `head_sha`, or two from the same reviewer, or one on `head_sha` and one on an older commit, or empty `head_sha`
- **THEN** it returns `REVIEW_REQUIRED`, and `get_pr_monitoring_status` includes a blocker starting with `PR #<n> requires review approval before merging` when the rules of the base branch require at least one approval

#### Scenario: Two distinct reviewers on the head SHA pass
- **WHEN** `resolve_review_decision` receives two `APPROVED` reviews from two distinct reviewers whose `commit_id` equals `head_sha`
- **THEN** it returns `APPROVED`

### Requirement: The review gate reads the required approval count of the rules
`devops pr monitor` SHALL read the `pull_request` rule of the base branch. It SHALL NOT name a review approval as a blocker when the rule sets `required_approving_review_count` to 0, or when the rules hold no `pull_request` rule, and no review requests changes. It SHALL name the review approval when the rule requires at least one approval, and when the rules cannot be read.

#### Scenario: A blocked pull request with an approval count of 0
- **WHEN** the `pull_request` rule of the base branch sets `required_approving_review_count` to 0, no review requests changes, no review approves the head, and the test calls `devops pr monitor <n>`
- **THEN** the output names no review approval as a blocker

#### Scenario: An approval count of 1 with no approval of the head
- **WHEN** the `pull_request` rule of the base branch sets `required_approving_review_count` to 1, no review approves the head, and the test calls `devops pr monitor <n>`
- **THEN** the output names the review approval as a blocker and the command exits 2

#### Scenario: The rules cannot be read
- **WHEN** the read of the rules of the base branch fails and no review approves the head
- **THEN** the output names the review approval as a blocker

#### Scenario: A review requests changes with an approval count of 0
- **WHEN** a review of the pull request requests changes and the `pull_request` rule sets `required_approving_review_count` to 0
- **THEN** the output names the requested changes as a blocker
