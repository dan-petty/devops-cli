# docs-job-result-bounds Specification

## Purpose

Generate the job result contract (`JOB_RESULTS`), grade trend thresholds (`JOB_GRADES`), and nested setting rows with schema bounds (`docs/CONFIGURATION.md`) directly from code sources (#5534).

## ADDED Requirements

### Requirement: Job result block generated from code contract
The `JOB_RESULTS` block in `docs/roadmap/job-success.md` SHALL be rendered from `LINE_PREFIX`, `PIPELINE_VERSION`, `RoadmapJob`, `SUCCESS_RESULTS`, `INFRA_CLASSES`, `NAME_CHARSET_PATTERN`, `FIRST_PASS`, and `JOB_RESULTS` in `src/devops_cli/roadmap/job_result.py` via `DocGenerator.synced_blocks()`.

#### Scenario: Changing a constant updates the JOB_RESULTS block
- **WHEN** `LINE_PREFIX` changes and `DocGenerator.synced_blocks()` runs
- **THEN** the `JOB_RESULTS` block reflects the updated prefix and a stale page fails `DocGenerator.check_docs()`

### Requirement: Trend constants rendered in JOB_GRADES
The `JOB_GRADES` block SHALL include `TREND_WINDOWS`, `TOP_CLASSES`, `MIN_VERSION_ATTEMPTS`, `BROKEN_ATTEMPTS`, `INFRA_ATTEMPTS`, and `INFRA_SHARE` from `src/devops_cli/roadmap/job_grade_report.py`.

#### Scenario: Changing a trend threshold updates JOB_GRADES
- **WHEN** `BROKEN_ATTEMPTS` is patched in `job_grade_report` and `DocGenerator.synced_blocks()` runs
- **THEN** the `JOB_GRADES` block contains the patched threshold

### Requirement: Nested settings and schema bounds in CONFIGURATION.md
`DocGenerator.generate_configuration_docs()` SHALL render individual dotted rows for nested `BaseModel` settings with type, default, and bounds from `model_json_schema()` (`minimum`, `maximum`, `exclusiveMinimum`, `exclusiveMaximum`), and `docs/roadmap/job-success.md` outside markers SHALL contain no duplicate generated table or threshold values.

#### Scenario: Nested bounded setting appears with upper bound
- **WHEN** `DocGenerator.generate_configuration_docs()` renders `RoadmapConfig`
- **THEN** nested settings such as `implement.deadline_ceiling_seconds` and `stage.plan_defect_limit` appear on their own rows with defaults and schema bounds
