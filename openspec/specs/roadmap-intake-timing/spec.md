# roadmap-intake-timing Specification

## Purpose

Measure per-phase durations of `devops roadmap intake` runs, emit OTLP step histogram metrics, record optional JSON lines logs, and render summary tables via `devops roadmap intake-timing`.

## Requirements

### Requirement: Phase durations of one intake run
One intake run SHALL record a duration for each of the six phases: `read`, `parse`, `embed`, `neighbour`, `model`, and `write`.

#### Scenario: Six phase entries
- **WHEN** a test runs intake with fakes that shift the fake clock by known durations per phase
- **THEN** the timing record holds all six phase entries, each equal to the sum of shifts in that phase

### Requirement: Phase samples in the step histogram
Each timed phase of an intake run SHALL send one sample to `devops_cli_roadmap_step_seconds` with row `intake` and the phase step name.

#### Scenario: Six step samples
- **WHEN** a test runs one confirmed intake with an OTLP fake collector
- **THEN** the collector holds at least one sample for each of the six step names under row `intake`

### Requirement: Append of timed runs to one file
`devops roadmap intake --timing-json <path>` SHALL append one JSON line per run holding `phases`, `total`, `model`, `host`, and `started_at`.

#### Scenario: Five runs append five lines
- **WHEN** `devops roadmap intake --timing-json <path>` runs five times
- **THEN** `<path>` contains five JSON lines, each with six phase numbers and `total`, `model`, `host`, and `started_at`

### Requirement: Markdown table of the runs
`devops roadmap intake-timing <path>` SHALL print a Markdown table with columns for the six phases, `other`, and `total` and one row per run.

#### Scenario: Five runs print five rows
- **WHEN** `devops roadmap intake-timing <path>` renders five recorded runs
- **THEN** the table header names all six phases, `other`, and `total`, and prints five run rows

### Requirement: Medians of the phases and the run
`devops roadmap intake-timing <path>` MUST print the median of each phase, of `other`, and of `total`.

#### Scenario: Median of five known values
- **WHEN** five runs have `read` durations 1, 2, 3, 4, and 5 seconds
- **THEN** the median row reports `read` as `3 s` and `total` as the median of the five totals

### Requirement: No record without the option
When `--timing-json` is omitted, `devops roadmap intake` SHALL write no timing file and print no timing line.

#### Scenario: No option, no record
- **WHEN** `devops roadmap intake` runs without `--timing-json` in a temporary directory
- **THEN** no timing file is created and stdout contains no timing line

### Requirement: The intake writes stay the same
Timing instrumentation MUST leave the label writes, field writes, and reason comment text unchanged.

#### Scenario: Timing on and timing off write the same
- **WHEN** intake runs twice with identical stubs, with and without `--timing-json`
- **THEN** both runs record the same issue writes and reason comment text

### Requirement: A page for the report command
`docs/roadmap/intake-timing.md` SHALL exist and help text of `devops roadmap intake-timing` SHALL name `docs/roadmap/intake-timing.md`.

#### Scenario: The help names the page
- **WHEN** `devops roadmap intake-timing --help` runs
- **THEN** the help text names `docs/roadmap/intake-timing.md` and that file exists

### Requirement: Intake call and run time limits
`RoadmapIntakeConfig` (`roadmap.intake`) SHALL default `call_timeout_s` to 110, `max_attempts` to 2, `backoff_s` to 2, and `total_timeout_s` to 120, each strictly positive. `GatewayIntakeModel.propose` SHALL pass `timeout=min(call_timeout_s, remaining total_timeout_s)` to `chat_structured`. It SHALL stop with `RoadmapTimeBudgetError` naming `roadmap.intake.total_timeout_s` and the phase before starting a model call once the budget elapses.

#### Scenario: Proposal call carries timeout and obeys total budget
- **WHEN** `GatewayIntakeModel` runs with default config or elapsed clock equal to `total_timeout_s`
- **THEN** `chat_structured` receives `timeout=call_timeout_s` when the budget holds it, a call that starts later receives the remaining budget, and an exhausted budget raises `RoadmapTimeBudgetError` naming `roadmap.intake.total_timeout_s` and `propose`

### Requirement: Time budget of one issue
The `total_timeout_s` budget of `GatewayIntakeModel` SHALL bound one candidate's proposal calls: it SHALL start in `propose` and again after each `propose`, so a slow embed spends none of it and a later candidate of the same round gets its own budget.

#### Scenario: Each issue of a round gets its own budget
- **WHEN** one `GatewayIntakeModel` serves five proposals that each take 60 s with `total_timeout_s` 120
- **THEN** all five proposals return and no `RoadmapTimeBudgetError` is raised

#### Scenario: A slow embed spends no proposal budget
- **WHEN** `embed` takes 200 s with `total_timeout_s` 120 and the proposal client answers at once
- **THEN** `propose` calls the proposal client and returns its proposal with no error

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
