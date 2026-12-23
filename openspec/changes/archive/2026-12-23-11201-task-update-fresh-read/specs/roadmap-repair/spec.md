## ADDED Requirements

### Requirement: Repair re-reads stalled items live
Before calling `write_issue_body`, `_repair_one` in `src/devops_cli/roadmap/repair.py` SHALL read the stalled item with `store.item(stalled.item.number, fresh=True)` so a cached brain copy cannot overwrite a recent GitHub edit.

#### Scenario: Repair reads live before rewriting body
- **WHEN** `apply_repair` processes a stalled item
- **THEN** `_repair_one` calls `store.item` with `fresh=True`
