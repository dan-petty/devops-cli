# Specification: `stage-plan-outcome`

## Purpose

Defines `plan=<n>` emission on `stage` result lines, LogQL stage plan query extraction, deterministic `plan_outcome` classification and funnel aggregation, and JSON/text reporting in `devops roadmap eval grades`.

## ADDED Requirements

### Requirement: Stage lines name the plan pull request

A `stage` result line for a staged item SHALL carry `plan=<n>` identifying the opened or updated plan pull request number.

#### Scenario: Stage job result line names the plan

- **WHEN** `run_stage_job` or `StageWriter` emits a `result=staged` result line after creating or updating plan pull request `5`
- **THEN** the logged result line includes `plan=5`

### Requirement: Plan outcome classifier and funnel grade stage deterministically

`plan_outcome` SHALL join implement result lines to the latest prior `stage` `result=staged` line of the same item and classify each unique plan PR into `success`, `failure` (`plan_needs_fix`, `plan_discarded`, `plan_closed`, `outside_plan`, `plan_defect`, `tests_lost` with summed failed implement tokens), or `open` with zero model calls. `stage_plan_query` SHALL contain `plan=(?P<plan>\S+)` and `by (plan)`. `WorkflowGrade.plan_outcome` and `render_grade_report` SHALL surface the funnel and failed implement tokens for `stage`.

#### Scenario: Mixed outcomes report funnel and failed tokens

- **WHEN** tests run `plan_outcome`, `plan_funnel`, `build_grade_report`, and `render_grade_report` with staged plans across verdict labels, closed plans, successful merged deliveries, and plan-class implement stops
- **THEN** JSON `stage.plan_outcome` and text output report accurate funnel counts (`Plans that build 1/2`, `Failed implement tokens 36200000`) with zero model calls
