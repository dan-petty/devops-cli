# stage-plan-outcome Specification

## Purpose

Defines `plan=<n>` emission on `stage` result lines, LogQL stage plan query extraction, deterministic `plan_outcome` classification and funnel aggregation, and JSON/text reporting in `devops roadmap eval grades`.

## Requirements

### Requirement: Stage lines name the plan pull request

A `stage` result line for a staged item SHALL carry `plan=<n>` identifying the opened or updated plan pull request number.

#### Scenario: Stage job result line names the plan

- **WHEN** `StageWriter` emits a `result=staged` result line after creating or updating plan pull request `5`
- **THEN** the logged result line includes `plan=5`

### Requirement: Plan outcome classifier and funnel grade stage deterministically

`plan_outcome` SHALL join implement lines to the latest prior `stage` `result=staged` line of the same item and classify each unique plan PR deterministically with zero model calls. `stage_plan_query` SHALL extract `plan=(?P<plan>\S+)` and group `by (plan)`, and `grade_report` SHALL report the funnel and failed implement tokens on `stage`.

#### Scenario: Mixed outcomes report funnel and failed tokens

- **WHEN** tests run `plan_outcome`, `plan_funnel`, `build_grade_report`, and `render_grade_report` with staged plans across verdict labels, closed plans, successful merged deliveries, and plan-class implement stops
- **THEN** JSON `stage.plan_outcome` and text output report accurate funnel counts (`Plans that build 1/2`, `Failed implement tokens 36200000`) with zero model calls

### Requirement: The plan reads take the containers of the grade report

The query of the stage plans and the read of the plan attempts SHALL select the lines with `RESULT_LINE_SELECTOR`, the selector of the grade report. The read of the plan attempts SHALL take only the lines of the jobs `stage` and `implement`.

#### Scenario: A scheduled run stages a plan

- **WHEN** Loki holds a `stage` line with `result=staged` and `plan=77` in the container `main`
- **THEN** the query of the stage plans gives 1 line for the plan `77`, and the query of the plan attempts starts with `RESULT_LINE_SELECTOR`
