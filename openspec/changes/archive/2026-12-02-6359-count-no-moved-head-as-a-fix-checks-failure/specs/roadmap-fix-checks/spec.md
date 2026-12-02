## ADDED Requirements

### Requirement: Repair step skips a moved head
When `open_checkout` clones a head branch whose remote tip exists and differs from the judged `status.head_sha`, the repair step SHALL return `skipped` with reason `Head has moved` and exit 0 without raising `RoadmapImplementError`.

#### Scenario: Worktree tip differs from the judged head
- **WHEN** the remote head branch tip in the repair checkout is not `status.head_sha`
- **THEN** the step returns `skipped` with reason `Head has moved`, raises no `RoadmapImplementError`, pushes nothing, and exits 0

### Requirement: Moved-head skip writes no result line and is counted
The fix-checks result writer SHALL emit no `roadmap job result:` line when a Job ends with `skipped` and a reason starting with `Head has moved`, while still annotating the Job, recording the unit, and adding one to `devops_cli_service_fix_checks_jobs_total` with `result="skipped"`.

#### Scenario: Skip emits no result line and increments counter
- **WHEN** `fix_checks_row` reports an ended Job whose log holds `result="skipped"` and `reason="Head has moved"`
- **THEN** it emits no `roadmap job result:` line and increments `devops_cli_service_fix_checks_jobs_total{result="skipped"}` by 1

### Requirement: Watch row re-reads the pull request head
The fix-checks watch row SHALL read the current head of the pull request before creating a fix-checks Job and create no Job when the head moved or the pull request is not open.

#### Scenario: Head moved before the Job start
- **WHEN** the watch row holds a verdict at head A and the pull request head is now B
- **THEN** the row creates no fix-checks Job for the unit at head A

## MODIFIED Requirements

### Requirement: The watch row starts one fix-checks Job for a due unit
In mode `plan` or `on` of `roadmap.fix_checks.mode`, the watch row SHALL re-read the pull request head and create one Job for each due unit whose head still matches, named `RepoRef.unit_name(fix-checks, "<pr>:<head>:<check>", item)`, that runs `devops roadmap step fix-checks` with `--repo`, `--pull`, `--head` and `--check`, and with `--confirm` only in mode `on`. A second create of the name SHALL get 409. Mode `off` SHALL send no request.

#### Scenario: Plan mode starts a Job and writes nothing to GitHub
- **WHEN** the watch row finds a finished bot delivery pull request with a failed `Tests & Coverage` check in mode `plan`
- **THEN** the cluster holds one fix-checks Job with no `--confirm`, and the row sends GitHub only read requests (GraphQL poll and pull request head read)

#### Scenario: A second create of the same unit gets 409
- **WHEN** the seam creates the Job of the same head and check twice
- **THEN** the second create raises the 409 error and the cluster holds one Job

#### Scenario: Mode on runs the step with confirm
- **WHEN** the mode is `on` and a unit is due
- **THEN** the args of the Job end with `--confirm`
