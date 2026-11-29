## ADDED Requirements

### Requirement: Scoped implement static checks omit constructs
`CONST_ROADMAP_IMPLEMENT_SCOPED_ROWS` SHALL list `("docs", "openspec")`, relying on the pre-push hook stage to run `constructs` once per push.

#### Scenario: Scoped check plan builds static row command without constructs
- **WHEN** `scoped_checks` builds the static check command from `CONST_ROADMAP_IMPLEMENT_SCOPED_ROWS`
- **THEN** the command runs `--only docs,openspec` and omits `constructs`.
