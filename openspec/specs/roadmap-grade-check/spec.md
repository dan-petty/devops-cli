# roadmap-grade-check Specification

## Purpose

Define the daily `grade-check` roadmap step that tracks workflow held grades with hysteresis, manages one deduplicated issue per workflow and repository, and replaces the 80% hold rule in job success documentation.

## Requirements

### Requirement: Held grade enters after 3 checks and exits on Wilson upper bound
`grade_check` SHALL promote a workflow's held grade to floor `F` only after 3 consecutive daily checks with at least 30 attempts and ratio `p >= F`, and SHALL exit `F` only when the Wilson 95% upper bound falls below `F`.

#### Scenario: Entry, hold, and exit of floor 80
- **WHEN** a workflow records 3 daily checks with `p = 0.82` and 30+ attempts, then an upper bound of `0.81`, then `0.75`
- **THEN** the held grade enters `80` after the 3 checks, remains `80` at `0.81`, and falls at `0.75`

### Requirement: Deduplicated issue lifecycle and triggers per workflow and repository
The step SHALL file at most one issue per `(job, repo)` through `intake_candidate(..., filed_by="agent")` without setting priority or milestone, tracked by hidden marker `devops-job-grade`, editing once when grade or top failure classes change, and closing after 7 consecutive `>= 80` daily checks (or 7 days after a merged measure-check PR with no rule changes at `100`).

#### Scenario: Plan mode, dry-run, idempotent runs, and closes
- **WHEN** `run_grade_check` runs in `plan` mode, `--dry-run`, and `on` mode across drop (`fix`), `100` (`test`), efficiency (`perf`), and 7-check recovery
- **THEN** `dry_run` makes zero requests, `plan` makes zero writes while logging planned actions, and `on` creates, edits on change only, and closes on recovery once each

### Requirement: Settings, CLI result line, CronWorkflow, and job-success documentation
`roadmap.grade_check.mode` (`RowMode`) SHALL default to `"plan"`, `devops roadmap step grade-check` SHALL log a `job=grade_check` result line, an Argo `CronWorkflow` SHALL run the step every 6 hours (`15 */6 * * *`) while each run builds one 7-day snapshot for each of 14 days so that a run counts a day once, a run that finds no change SHALL write no comment and no issue update, and `docs/roadmap/job-success.md` SHALL document the held-grade rule instead of the 80% rule.

#### Scenario: Settings, CronWorkflow, and docs tests pass
- **WHEN** tests run `pytest tests/docs/test_docs.py`, `kube-linter`, and `tests/roadmap/test_job_result.py`
- **THEN** all checks pass with `roadmap.grade_check.mode` validated as `RowMode` and `docs/roadmap/job-success.md` stating the held-grade rule

#### Scenario: Two runs on one day
- **WHEN** the step runs at 05:15 and at 11:15 on one day with the same result lines
- **THEN** each run builds 14 snapshots 1 day apart, the held grade is the same, and the second run edits no issue

### Requirement: Grade-check logs setup failures and plans the Loki URL
`run_grade_check` SHALL emit one `grade_check` result line with `result=failed` and re-raise when setup (`resolve_loki_url` or `get_github_session`) raises `DevOpsCLIError`, and `dry_run_grade_check` SHALL plan the Loki query with `GET <loki_url>/loki/api/v1/query?...` from `--loki-url` or `loki.url` rather than `api.github.com`.

#### Scenario: Setup failure emits result=failed before raising
- **WHEN** `resolve_loki_url()` raises `KubernetesLoggingError` or `get_github_session()` raises `DevOpsCLIError` during `run_grade_check`
- **THEN** one `grade_check` result line with `result=failed` is logged and the exception is re-raised

#### Scenario: Dry-run plans configured Loki endpoint
- **WHEN** `devops roadmap step grade-check -R dan-petty/devops-cli --loki-url http://loki.example.invalid:3100 --dry-run` executes
- **THEN** the output prints `GET http://loki.example.invalid:3100/loki/api/v1/query` and does not include `api.github.com/loki`
