## REMOVED Requirements

### Requirement: Selections skip the tracker issue
**Reason**: The hosted shared project brain plan (#9643, #9689) drops the per-repository brain tracker issue, `CONST_ROADMAP_BRAIN_TRACKER_MARKER`, and `is_brain_tracker_issue`.
**Migration**: Existing `item.is_tracker` checks continue to exclude roadmap tracker epics from selections.

## MODIFIED Requirements

### Requirement: Transactions, audit trail, and instruments
Upkeep tasks SHALL apply changes via `WATCH/MULTI/EXEC`, stop cleanly on `SIGTERM` (`result=stopped`, exit `0`), exit `75` on Valkey errors, emit IDs-only JSON logs with no `brain-events` stream and no hidden comment blocks, and update the four active `devops_cli_brain_*` upkeep instruments with no undurable gauge.

#### Scenario: Safe stop and audit telemetry
- **WHEN** a Valkey connection error or `SIGTERM` occurs during upkeep, or a change is audited
- **THEN** connection errors exit `75` with zero GitHub calls, `SIGTERM` records `result=stopped` exiting `0`, audit logs emit IDs-only JSON with zero `XADD` commands, and no `devops_cli_brain_undurable_entries` series is emitted
