## ADDED Requirements

### Requirement: Drift table folds long resource addresses
The `devops tf drift` table SHALL render its `Address` column with `overflow="fold"` so each long address continues on the next lines of its cell with no ellipsis. JSON drift output SHALL remain unchanged.

#### Scenario: Long address in an 80-column drift table
- **WHEN** a test renders `devops tf drift` at width 80 with `module.repository["github-workflows"].github_repository.this`
- **THEN** the output holds no ellipsis, joining the folded Address cells gives the whole address, and `--json` reports the same address
