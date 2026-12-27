## MODIFIED Requirements

### Requirement: Every metric is a declared instrument sent through emit
devops-cli SHALL send each OTLP metric through `emit()` with an instrument that `INSTRUMENTS` holds. No module other than `telemetry/instruments.py` SHALL call a metric method of the telemetry client (`increment_counter`, `record_gauge`, `record_histogram`). A call on `GLOBAL_METRICS`, the Prometheus registry that the Service serves on `/metrics`, sends no OTLP metric.

#### Scenario: The source tree keeps the rule
- **WHEN** a person runs `git grep -nE '\.(increment_counter|record_gauge|record_histogram)\(' -- src/devops_cli`
- **THEN** each line is in `src/devops_cli/telemetry/instruments.py`, or is a call on `GLOBAL_METRICS`

#### Scenario: A module writes a metric by name
- **WHEN** a module calls `get_tracer().record_gauge("devops_cli_example", 1.0)`
- **THEN** the `git grep` command of the scenario "The source tree keeps the rule" prints that call

#### Scenario: A module emits an undeclared instrument
- **WHEN** a module builds `Instrument("devops_cli_example_total", InstrumentKind.COUNTER, "1", "x")`, passes it to `emit()`, and a person runs `devops docs generate`
- **THEN** `docs/TELEMETRY.md` has no row for the metric, because its table lists the entries of `INSTRUMENTS` only

### Requirement: No instrument attribute is named job or instance
The resource of a process sets the Prometheus labels `job` and `instance`, and a data point attribute with either name is lost. So no `emit()` call SHALL send an attribute named `job` or `instance`.

#### Scenario: The source tree keeps the rule
- **WHEN** a person runs `git grep -nE 'emit\(.*"(job|instance)"' -- src/devops_cli`
- **THEN** the command prints nothing

#### Scenario: A module sends the attribute job
- **WHEN** a module calls `emit(COMMAND_TOTAL, 1.0, {"job": "stage"})`
- **THEN** the `git grep` command of the scenario "The source tree keeps the rule" prints that call, and it does not print `emit(COMMAND_TOTAL, 1.0, {"row": "stage"})`

#### Scenario: A module sends the attribute job in a name or with a double star
- **WHEN** a module sets `labels = {"job": "stage"}` and calls `emit(COMMAND_TOTAL, 1.0, labels)` and `emit(COMMAND_TOTAL, 1.0, {**labels, "x": 1})`
- **THEN** the `git grep` command prints neither call, so the review of a change reads the labels that a variable holds

### Requirement: Alternatives coverage instruments are declared
`INSTRUMENTS` SHALL hold the gauge `devops_cli_roadmap_alternatives_unchecked_items` (unit `1`), the gauge `devops_cli_roadmap_alternatives_oldest_check_age_seconds` (unit `s`) and the histogram `devops_cli_roadmap_alternatives_searches` (unit `1`). The alternatives job SHALL send them through `emit()`.

#### Scenario: The registry holds the three instruments
- **WHEN** a test reads `INSTRUMENTS`
- **THEN** it finds the three names with the kinds gauge, gauge and histogram, and the units `1`, `s` and `1`
- **AND** no name of a gauge ends in `_total`
