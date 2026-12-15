## MODIFIED Requirements

### Requirement: The devops-cli dashboard shows the embedding cache hit share
The devops-cli dashboard SHALL have the panel "Cache: share of embedding lookups that hit", which divides the embedding cache hits of each window by the lookups of the window, and shows 0 for a window with lookups and no hits. The window SHALL be `$__rate_interval` with a Min step of 15m.

#### Scenario: The panel query
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** its query is `(sum(increase(devops_cli_embedding_cache_lookups_total{job=~"$job",result="hit"}[$__rate_interval])) or sum(increase(devops_cli_embedding_cache_lookups_total{job=~"$job"}[$__rate_interval])) * 0) / sum(increase(devops_cli_embedding_cache_lookups_total{job=~"$job"}[$__rate_interval]))`
- **AND** its Min step is 15m

### Requirement: The tool-call instruments are declared and documented
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_tool_calls_total` and `devops_cli_roadmap_tool_limit_hits_total` as counters with the unit `1`, `devops_cli_roadmap_tool_answer_chars` as a histogram with the unit `{char}`, and `devops_cli_roadmap_tool_calls_per_run` as a histogram with the unit `{call}`. `docs/TELEMETRY.md` SHALL list each one with its kind and its unit.

#### Scenario: The registry and the document list the four instruments
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list the four names with the same kind and the same unit

### Requirement: The devops-cli dashboard shows the alternatives check
The devops-cli dashboard SHALL have the row "Alternatives Check" with the panels "Alternatives Unchecked Items", "Alternatives Oldest Check Age" and "Alternatives Searches per Check". Each query SHALL read its instrument through the function of its kind: a gauge through `last_over_time`, the histogram through `increase`.

#### Scenario: The queries of the three panels
- **WHEN** `uv run pre-commit run check-jsonschema --all-files --hook-stage manual` runs
- **THEN** the queries are `sum by (repo) (last_over_time(devops_cli_roadmap_alternatives_unchecked_items{job=~"$job"}[1d]))`, `max by (repo) (last_over_time(devops_cli_roadmap_alternatives_oldest_check_age_seconds{job=~"$job"}[1d]))`, and `histogram_avg(sum by (verdict) (increase(devops_cli_roadmap_alternatives_searches{job=~"$job"}[1d])))` with `histogram_count` of the same selector

### Requirement: The row seconds histogram is declared and documented
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_row_seconds` as a histogram with the unit `s` and the attributes `repo`, `row` and `result`, and `lane` in a round of the Service. `docs/TELEMETRY.md` SHALL list it. One repository SHALL add at most 54 series: 18 rows x 3 results, because each row is in one lane only, and the buckets add no series.

#### Scenario: The registry and the document list the histogram
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_row_seconds`, and the registry gives the kind histogram and the unit `s`

#### Scenario: The series of one repository are bounded
- **WHEN** a test counts the rows of the due table and the results of a job
- **THEN** it finds 18 rows and 3 results

### Requirement: The step seconds histogram is declared and documented
`INSTRUMENTS` SHALL hold the histogram `devops_cli_roadmap_step_seconds` (unit `s`, attributes `repo`, `row`, `step`, `result`). `docs/TELEMETRY.md` SHALL list it. One repository SHALL add at most 4 series to the histogram for the stage row (2 steps, 2 results). The buckets SHALL add none.

#### Scenario: The registry and the document list the instrument
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_step_seconds`, and the registry gives the kind histogram with the unit `s`

#### Scenario: The instrument text states the series count
- **WHEN** a test reads the description of the instrument
- **THEN** the histogram text holds "4 series"

### Requirement: The intake outcome counter is declared and documented
`INSTRUMENTS` SHALL hold the counter `devops_cli_roadmap_intake_candidates_total` (unit `1`, attributes `repo` and `result`). The `result` SHALL be `placed`, `duplicate`, `skipped` or `failed`. `docs/TELEMETRY.md` SHALL list the counter. One repository SHALL add 4 series, and the text of the instrument SHALL say "4 series".

#### Scenario: The registry and the document list the counter
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_intake_candidates_total`, the registry gives the kind counter with the unit `1`, and the text holds "4 series"

### Requirement: The implement series are counted in the text of the instrument
One repository SHALL add 6 series for the implement row (3 steps, 2 results), and the buckets SHALL add none. The text of the instrument SHALL say "6 series", and `docs/TELEMETRY.md` SHALL hold it.

#### Scenario: The text states the series counts
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both hold "6 series" for the implement row and "10 series" for the stage row

### Requirement: The cut counter is declared and documented
`INSTRUMENTS` SHALL hold `devops_cli_roadmap_tool_cuts_total` as a counter with the unit `1`, and `docs/TELEMETRY.md` SHALL list it with its kind and unit. The end of a run SHALL add 1 to the counter for each cut answer with the labels tool, row, toolset and cap, and SHALL add nothing for an answer that no cap cut.

#### Scenario: One cut answer adds one count
- **WHEN** a test calls `end_run` with a trace that holds one cut call and one whole call
- **THEN** the counter receives one data point of value 1 with the labels of the cut call, and none for the whole call

#### Scenario: The registry and the document list the counter
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both list `devops_cli_roadmap_tool_cuts_total` with the kind Counter and the unit 1

### Requirement: The parked items gauge is declared and documented

`INSTRUMENTS` SHALL hold `devops_cli_roadmap_parked_items` as a gauge with the unit `1`. Its description SHALL name the labels `repo` and `phase` and say that a parked item is one that neither the stage row nor the implement row takes. `docs/TELEMETRY.md` SHALL list the gauge with its kind and unit.

#### Scenario: The instrument list holds the parked gauge
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** it finds `devops_cli_roadmap_parked_items` as a gauge with the unit `1`, and the document lists it

### Requirement: The stalled items description names the parked item

The description of `devops_cli_roadmap_stalled_items` SHALL say that a Ready or Planned item that neither the stage row nor the implement row selects is parked and is not stalled. `docs/TELEMETRY.md` SHALL hold the same text.

#### Scenario: The stalled description names parked items
- **WHEN** `uv run pre-commit run docs-check --all-files --hook-stage manual` runs
- **THEN** both contain the word `parked`
