## REMOVED Requirements

### Requirement: Schedule comment and ADR updated
**Reason**: The requirement asked for text in ADR 0014, which ADR 0043 superseded, and `docs/adr/README.md` says: do not amend a superseded record. A scenario title of a MODIFIED requirement cannot change, so the requirement goes and the next one takes its place without the clause.
**Migration**: The requirement "Schedule comment removed" keeps the clause on the schedule trigger and the schedule comment.

## ADDED Requirements

### Requirement: Schedule comment removed
The CI workflow MUST hold no schedule trigger and no schedule comment.

#### Scenario: Schedule comment after removal
- **WHEN** `uv run pre-commit run actionlint --hook-stage manual --all-files`, `uv run pre-commit run zizmor --hook-stage manual --all-files`, and `uv run pre-commit run docs-check --hook-stage manual --all-files` run.
- **THEN** The command passes, and `ci.yml` holds no schedule comment.
