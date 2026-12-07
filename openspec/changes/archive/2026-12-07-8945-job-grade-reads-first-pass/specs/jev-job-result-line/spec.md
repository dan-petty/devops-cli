## MODIFIED Requirements

### Requirement: Grade report includes Jev job
`devops roadmap eval grades` SHALL include a row for `jev` scored from its result lines using `SUCCESS_RESULTS` and the `first_pass` field of lines for jobs in `FIRST_PASS`.

#### Scenario: Grade report includes Jev row
- **WHEN** `build_grade_report` renders from Loki data containing a `jev` result line
- **THEN** the report includes a `jev` workflow row
