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
