## ADDED Requirements

### Requirement: Sans-serif body typography for HTML reports
The shared report stylesheet (`src/devops_cli/design/css/report.css`) SHALL set `body` `font-family` to `var(--font-family-sans)` and SHALL NOT use `var(--font-family-serif)`, so self-hosted and offline HTML reports render crisp sans-serif text without falling back to system serif faces.

#### Scenario: Report stylesheet sets sans-serif on body
- **WHEN** `tests/design/test_report_css.py` inspects `report.css`
- **THEN** the `body` rule sets `font-family: var(--font-family-sans);` and `report.css` holds no `var(--font-family-serif)` reference
