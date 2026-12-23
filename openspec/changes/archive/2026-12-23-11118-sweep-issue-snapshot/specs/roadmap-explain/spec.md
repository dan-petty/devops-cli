## MODIFIED Requirements

### Requirement: Roadmap store opener uses the intake listing snapshot
`roadmap_shared._open_store` SHALL pass `listing=intake_listing()` to `get_roadmap_store` so CLI commands including `devops roadmap explain` reuse saved snapshots and fetch only the open issues and the issues changed since the snapshot watermark on subsequent runs.

#### Scenario: Explain opens the store with the intake listing
- **WHEN** `explain_cmd` opens the store through `_open_store`
- **THEN** `get_roadmap_store` receives `listing=intake_listing()`

#### Scenario: Second run reads only issues updated since the watermark
- **WHEN** `_open_store` runs twice for a repository with a saved snapshot
- **THEN** the second run requests only the open issues and the issues updated at or after the watermark
