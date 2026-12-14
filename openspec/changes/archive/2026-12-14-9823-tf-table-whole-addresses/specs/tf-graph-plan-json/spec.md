## ADDED Requirements

### Requirement: Graph tables fold long resource addresses
The `devops tf graph` table SHALL render its `Address` and `Depends On` columns with `overflow="fold"`. The `devops tf graph --resource` blast-radius table SHALL render its `Impacted Address` column with `overflow="fold"`.

#### Scenario: Long address in 80-column graph tables
- **WHEN** a test renders `devops tf graph` and `devops tf graph --resource` at width 80 with `module.repository["github-workflows"].github_repository.this`
- **THEN** neither table holds an ellipsis and joining the folded address cells gives the whole address
