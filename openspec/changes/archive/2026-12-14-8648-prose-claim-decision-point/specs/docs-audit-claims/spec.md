## ADDED Requirements

### Requirement: Prose-only claims decision point
The decision point registry SHALL register `docs.prose_claim` with bands `continue`, `review`, and `flag`, start cuts holding 0 cases in `POINT_CUTS` and `FIT_BAR_POINTS`, and fit-bar enforcement refusing mode `on` until 30 labelled cases pass.

#### Scenario: Registry lookup and fit bar enforcement
- **WHEN** `docs.prose_claim` is looked up in `REGISTRY` and loaded in mode `on` with 0-case start cuts
- **THEN** the point exposes bands `continue`, `review`, and `flag` and settings validation refuses mode `on`

### Requirement: Weekly rotating prose-claim audit in docs-audit
`docs-audit` SHALL collect prose-only claims (holding no inline code spans) in path and line order, rotate a window of `roadmap.docs_audit.prose_claim_limit` claims each ISO week, send location, claim text, and code evidence to `docs.prose_claim`, add one `possible missing implementation` group only for band `flag` in mode `on`, record only in mode `shadow`, and make zero calls in mode `off` or `--dry-run`.

#### Scenario: Flag band in mode on versus shadow and off
- **WHEN** `docs-audit` runs on a prose-only claim with a stub `docs.prose_claim` returning `flag`
- **THEN** mode `on` emits one `possible missing implementation` group, mode `shadow` logs a decision record with zero groups, and mode `off` makes zero calls
