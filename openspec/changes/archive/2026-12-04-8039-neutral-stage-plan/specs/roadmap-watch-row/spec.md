## MODIFIED Requirements

### Requirement: The status lane runs the watch row
The status lane SHALL hold a row named `watch` that replaces `pr_conflicts`. The row SHALL need no clone, SHALL call no model, and SHALL be due on a first run and every `DEFAULT_ROADMAP_WATCH_INTERVAL_MINUTES` minutes.

#### Scenario: The status lane table holds watch
- **WHEN** the status lane table is read
- **THEN** it holds `watch` and not `pr_conflicts`, and `watch` needs no clone and is due on a first run
