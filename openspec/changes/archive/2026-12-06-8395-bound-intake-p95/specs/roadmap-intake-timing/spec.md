## ADDED Requirements

### Requirement: Intake call and run time limits
`RoadmapIntakeConfig` (`roadmap.intake`) SHALL default `call_timeout_s` to 45, `max_attempts` to 2, `backoff_s` to 2, and `total_timeout_s` to 120, each strictly positive. `GatewayIntakeModel.propose` SHALL pass `timeout=call_timeout_s` to `chat_structured` and stop with `RoadmapTimeBudgetError` naming `roadmap.intake.total_timeout_s` and the phase before starting a model call once `total_timeout_s` elapses.

#### Scenario: Proposal call carries timeout and obeys total budget
- **WHEN** `GatewayIntakeModel` runs with default config or elapsed clock equal to `total_timeout_s`
- **THEN** `chat_structured` receives `timeout=call_timeout_s` and an exhausted budget raises `RoadmapTimeBudgetError` naming `roadmap.intake.total_timeout_s` and `propose`

### Requirement: Time budget of one issue
The `total_timeout_s` budget of `GatewayIntakeModel` SHALL bound one issue: it starts at `embed` and again after each `propose`, so a later issue of the same round gets its own budget.

#### Scenario: Each issue of a round gets its own budget
- **WHEN** one `GatewayIntakeModel` serves five proposals that each take 60 s with `total_timeout_s` 120
- **THEN** all five proposals return and no `RoadmapTimeBudgetError` is raised

### Requirement: Proposal retries and phase error attribution
`GatewayIntakeModel.propose` SHALL retry retryable non-timeout `AIClientError` HTTP 5xx statuses after `backoff_s` up to `max_attempts`, and raise `ModelGatewayUnreachableError` naming `propose` (and the HTTP status on failure after exhausting attempts or on timeout). `GatewayIntakeModel.embed` SHALL raise `ModelGatewayUnreachableError` naming `embed` on failure.

#### Scenario: Retryable 503 recovers or reports phase and status
- **WHEN** `chat_structured` raises `AIClientError` with status 503 once and then succeeds, or fails on all `max_attempts`
- **THEN** one recovery sleeps `backoff_s` via `clock.sleep` and succeeds, while repeated failures raise `ModelGatewayUnreachableError` naming `propose` and `503`

### Requirement: Timing record of a failed run
`devops roadmap intake --timing-json <path>` SHALL append the timing record before exiting when planning or applying intake raises an error.

#### Scenario: Stopped run writes completed phases
- **WHEN** intake runs with `--timing-json <path>` and raises `RoadmapTimeBudgetError` during `propose`
- **THEN** the command exits non-zero and `<path>` contains one timing record with the completed phase durations

### Requirement: p95 and low-sample summary in intake-timing
`devops roadmap intake-timing <path>` SHALL render a nearest-rank `p95 (n=<N>)` row for each phase, `other`, and `total` plus a line naming `n` and the first and last `started_at` when `n >= 20`, and SHALL render a `low sample (n=<N>)` row without numeric p95 values when `0 < n < 20`.

#### Scenario: Twenty runs render p95 and five runs render low sample
- **WHEN** `render_timing_report` renders 20 records with totals 1..20 seconds, or 5 records
- **THEN** the 20-run report includes `p95 (n=20)` with total `19 s` and first/last `started_at`, while the 5-run report includes `low sample (n=5)` with no p95 value
