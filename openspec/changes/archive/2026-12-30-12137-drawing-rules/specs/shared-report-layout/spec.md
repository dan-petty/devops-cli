# Spec Delta

## MODIFIED Requirements

### Requirement: Status marks
A status mark SHALL be an inline SVG shape with a word: a circle with a check for "OK", a triangle with "!" for "Warn", a hexagon with "x" for "Fail", a square with "i" for "Info" and a dashed circle for "Not known".

#### Scenario: Each status mark
- **WHEN** `uv run pytest tests/design/test_report_template.py::test_status_marks` renders a sample report with each status
- **THEN** each status shows the named SVG shape and its word
