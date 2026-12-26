# Spec Delta

## MODIFIED Requirements

### Requirement: Shared brain index reads follow the repository access rule
`brain_service._shared_records` and `read_brain_entry` SHALL read the shared Valkey brain index of `repo` only when `devops_cli.ai.rag.scope.can_read_repository(repo)` allows it. In the brain endpoint the list `service.repos` SHALL decide in its place. A refused, absent, or failing visibility lookup SHALL fail closed, return `None` without calling `brain_index_for`, and let `search_brain` serve any remembered local result marked `local`.

#### Scenario: Private repository outside the task scope is refused
- **WHEN** a run outside the task scope of `private/repo` calls `_shared_records("private/repo")` or `read_brain_entry("item:7", "private/repo")`
- **THEN** both return `None` and never call `brain_index_for`

#### Scenario: Private task repository and public repository are allowed
- **WHEN** `private/repo` is the task repository of the run, or `acme/widgets` has stored RAG visibility `public`
- **THEN** `_shared_records` returns the stored Valkey entries for that repository

#### Scenario: The brain endpoint
- **WHEN** the brain endpoint reads a private repository of `service.repos`, and a public repository that the list does not hold
- **THEN** the first read gives its entries, and the second gives none
