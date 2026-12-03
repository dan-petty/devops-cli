## MODIFIED Requirements

### Requirement: Owner-only classes and owner-decision index
`OWNER_ONLY_CLASSES` SHALL define all nine owner-only classes (`merges`, `secrets`, `repository settings`, `hardware`, `hosts`, `releases`, `spend caps`, `thresholds`, `private data`) with non-empty quotes from `AGENTS.md:11`, `AGENTS.md:16`, `AGENTS.md:21`, `CONTRIBUTING.md`, ADR 0013, or ADR 0048, and the owner-decision index SHALL read ADR 0038 first followed by dated owner-decision comments with exact quotes and no job markers while ignoring bare `OWNER` author associations.

#### Scenario: Owner index excludes bare association
- **WHEN** the index inspects ADR 0038 plus a dated owner-decision comment and a plain `OWNER` comment without a dated line or quote
- **THEN** ADR 0038 and the dated owner-decision comment are indexed while the plain `OWNER` comment is excluded.

## ADDED Requirements

### Requirement: Owner-only quotes come from sources in force
Each quote of `OWNER_ONLY_CLASSES` SHALL be in the text of its source, and no later record SHALL supersede that source.

#### Scenario: The spend caps class cites the record in force
- **WHEN** ADR 0047, ADR 0048 and ADR 0049 supersede ADR 0021
- **THEN** the class `spend caps` quotes ADR 0048, and its quote is in the text of ADR 0048
