# Spec Delta

## MODIFIED Requirements

### Requirement: Deduplicated issue lifecycle and triggers per workflow and repository
The step SHALL file at most one open issue per `(job, repo)` through `intake_candidate(..., filed_by="agent")` without setting priority or milestone, tracked by hidden marker `devops-job-grade`, editing once when grade or top failure classes change, and closing an issue below grade `100` after 7 consecutive `>= 80` daily checks with no efficiency signal.

#### Scenario: Plan mode, dry-run, idempotent runs, and closes
- **WHEN** `run_grade_check` runs in `plan` mode, `--dry-run`, and `on` mode across drop (`fix`), `100` (`test`), efficiency (`perf`), and 7-check recovery
- **THEN** `dry_run` makes zero requests, `plan` makes zero writes while logging planned actions, and `on` creates, edits on change only, and closes on recovery once each

## ADDED Requirements

### Requirement: A closed grade-100 issue covers its period
The step SHALL plan no new grade-100 issue while the newest closed issue of the workflow with marker grade `100` is in the current grade-100 period. A new period SHALL start when a daily check after the close misses a first pass, or when the workflow returns to grade `100` from another held grade after the close.

#### Scenario: Closed after the last missed first pass
- **WHEN** a workflow holds grade `100`, and its grade-100 issue closed after the last daily check that missed a first pass
- **THEN** the run plans no create

#### Scenario: A first pass is missed after the close
- **WHEN** a daily check after the close misses a first pass, and the workflow then holds grade `100` again
- **THEN** the run plans one create

#### Scenario: The grade returns from `too few`
- **WHEN** the held grade becomes `too few` after the close, and the newest daily check enters grade `100` again
- **THEN** the run plans one create

### Requirement: An open grade issue ends at `too few`
The step SHALL close an open grade issue of each marker grade with one comment that names the held grade `too few` when the held grade becomes `too few`, and the next run SHALL plan no change for it.

#### Scenario: The held grade becomes `too few`
- **WHEN** an issue with marker grade `100` or `70` is open, no 3 daily checks in a row have 30 attempts, and the step runs two times in mode `on`
- **THEN** the first run posts one comment and closes the issue, and the second run plans no create, no edit and no close

### Requirement: A run shows its baseline read
Each run SHALL give the number of workflows with a recorded 28-day baseline as `baselines` in its JSON line. A run that reads no baseline SHALL log one warning line that names the repository and the cause: no `prometheus.url`, or no recorded series.

#### Scenario: No address or no series
- **WHEN** the step runs with no Prometheus address, and again with a Prometheus reply that holds no series
- **THEN** each run logs one warning line with its cause, gives `"baselines":0`, and ends with `result=checked`

#### Scenario: The Workflow has the address
- **WHEN** `uv run pre-commit run argo-lint --all-files --hook-stage manual` and `uv run pre-commit run kubeconform --all-files --hook-stage manual` check WorkflowTemplate `grade-check` with `DEVOPS_CLI_PROMETHEUS_URL`
- **THEN** both commands pass
