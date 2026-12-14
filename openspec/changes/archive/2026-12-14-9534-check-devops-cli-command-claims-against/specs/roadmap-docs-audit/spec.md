# Spec Delta

## ADDED Requirements

### Requirement: The docs-audit step turns the command check off for the devops-cli clone
The docs-audit step SHALL pass `check_commands=False` to `collect_claim_groups` for a repository whose clone holds `src/devops_cli`, and SHALL call it with the default for each other repository.

#### Scenario: The arguments of the claims check
- **WHEN** a test runs the docs-audit collection for a fake clone that holds `src/devops_cli` and for one that holds none, and it records the arguments of `collect_claim_groups`
- **THEN** the first call holds `check_commands=False` and the second call holds no `check_commands` argument
