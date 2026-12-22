## ADDED Requirements

### Requirement: Weekly entries key uses canonical brain_store format
`brain_weekly.entries_key(repo)` SHALL delegate to `brain_store.entries_key(repo)` and return `roadmap:v1:brain-entries:<owner>/<name>`.

#### Scenario: Repository key format
- **WHEN** `brain_weekly.entries_key("example-org/project")` runs
- **THEN** it returns `"roadmap:v1:brain-entries:example-org/project"`
