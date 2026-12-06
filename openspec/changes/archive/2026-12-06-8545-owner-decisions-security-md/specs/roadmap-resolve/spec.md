## MODIFIED Requirements

### Requirement: Owner-only classes and owner-decision index
`OWNER_ONLY_CLASSES` SHALL define the eight owner-only classes (`merges`, `secret values`, `hardware`, `config edits`, `releases`, `spend caps`, `thresholds`, `private data`) with quotes from in-force sources, and the owner-decision index SHALL read `SECURITY.md#agent-steps` (`2026-12-03`) and `AGENTS.md#rules-for-every-task` (`Only a person`) first, followed by dated owner comments, ignoring bare `OWNER` comments and job markers.

#### Scenario: Owner index reads SECURITY.md and AGENTS.md before dated comments
- **WHEN** `SECURITY.md` holds `## Agent Steps` with the `2026-12-03` lead rule and bullets, `AGENTS.md` holds the `Only a person` paragraph under `## Rules for every task`, and an issue has a dated `OWNER` comment
- **THEN** `read_owner_decisions` returns the `SECURITY.md#agent-steps` decisions dated `2026-12-03`, followed by the `AGENTS.md#rules-for-every-task` decision starting with `Only a person`, followed by the dated comment

#### Scenario: Owner index excludes bare association
- **WHEN** the index inspects `SECURITY.md` and `AGENTS.md` plus a dated owner-decision comment and a plain `OWNER` comment without a dated line or quote
- **THEN** the file decisions and the dated owner-decision comment are indexed while the plain `OWNER` comment is excluded
