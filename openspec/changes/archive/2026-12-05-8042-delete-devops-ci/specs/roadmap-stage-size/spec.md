## MODIFIED Requirements

### Requirement: Telemetry and workflow documentation
`docs/TELEMETRY.md` SHALL document `size_bucket` and `item_class` for all three counters, and `docs/ROADMAP_WORKFLOW.md` SHALL document `stage.size` in the stage record key table.

#### Scenario: Docs generation stays in sync
- **WHEN** `uv run devops docs generate --check` and `uv run devops docs check` run
- **THEN** both pass without drift
