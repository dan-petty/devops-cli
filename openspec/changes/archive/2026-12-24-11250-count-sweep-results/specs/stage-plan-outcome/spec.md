## ADDED Requirements

### Requirement: The plan reads take the containers of the grade report

The query of the stage plans and the read of the plan attempts SHALL select the lines with `RESULT_LINE_SELECTOR`, the selector of the grade report. The read of the plan attempts SHALL take only the lines of the jobs `stage` and `implement`.

#### Scenario: A scheduled run stages a plan

- **WHEN** Loki holds a `stage` line with `result=staged` and `plan=77` in the container `main`
- **THEN** the query of the stage plans gives 1 line for the plan `77`, and the query of the plan attempts starts with `RESULT_LINE_SELECTOR`
