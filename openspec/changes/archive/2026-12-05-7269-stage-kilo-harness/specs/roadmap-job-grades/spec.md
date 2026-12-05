## ADDED Requirements

### Requirement: Per-engine eval grades
`devops roadmap eval grades` SHALL compute and render per-engine grade rows holding the grade, success ratio, plans that build, first passes, tokens per success, and seconds per success for each engine with stage result lines.

#### Scenario: Two engine rows
- **WHEN** `LokiFake` serves stage result lines for both `coder` and `kilo` engines and the grade report runs
- **THEN** the report contains one `EngineGrade` row per engine and renders their grades, success ratios, plans that build, first passes, tokens per success, and seconds per success
