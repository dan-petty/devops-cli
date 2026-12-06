## ADDED Requirements

### Requirement: Transfer delegates to gh issue transfer
`devops gh issue transfer <number> <destination-repo> [-R <repo>] [--dry-run]` SHALL delegate to `gh issue transfer <number> <destination-repo>` once (`max_retries=0`) with zero prior REST requests, forward `gh`'s stdout, stderr, and exit code unchanged, and charge the `graphql` rate-limit resource.

#### Scenario: Transfer with repository and dry run
- **WHEN** the user runs `devops gh issue transfer 7 owner/dest -R owner/src --dry-run`
- **THEN** zero `gh` processes run and the planned argv holds `issue transfer 7 owner/dest --repo owner/src`

#### Scenario: Live transfer forwards argv and output
- **WHEN** the user runs `devops gh issue transfer 7 owner/dest -R owner/src`
- **THEN** `gh issue transfer 7 owner/dest --repo owner/src` runs once cleanly
