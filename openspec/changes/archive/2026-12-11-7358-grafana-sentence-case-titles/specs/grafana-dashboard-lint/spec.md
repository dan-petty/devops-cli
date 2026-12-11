## ADDED Requirements

### Requirement: Sentence-case panel title rule
For non-upstream dashboards, the dashboard linter SHALL report a warning when any visualisation or row panel title uses Title Case, while permitting capitals on the first word, acronyms, unit symbols, and proper names.

#### Scenario: Title Case panel and row titles warn
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a visualisation or row panel titled `CPU Usage`
- **THEN** it returns a warning naming `CPU Usage`

#### Scenario: Allowed capitals pass
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a panel titled `Requests to GitHub API in MB`
- **THEN** it returns no title warning for that panel

### Requirement: Visualisation panel description rule
For non-upstream dashboards, the dashboard linter SHALL report a warning when a visualisation panel has no description, and SHALL exempt row panels and upstream copies.

#### Scenario: Visualisation panel without description warns
- **WHEN** `lint_dashboard` runs on a non-upstream dashboard containing a visualisation panel titled `CPU usage` with no description
- **THEN** it returns a warning naming `CPU usage`

#### Scenario: Row panels and upstream copies are exempt
- **WHEN** `lint_dashboard` runs on a row panel with no description or an upstream copy with a Title Case panel and no description
- **THEN** it returns no title or description warning for those panels
