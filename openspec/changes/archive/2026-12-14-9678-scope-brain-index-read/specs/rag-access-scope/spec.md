# rag-access-scope Specification Delta

## ADDED Requirements

### Requirement: Shared brain index reads follow the repository access rule
`devops_cli.roadmap.brain_service._shared_records` and `devops_cli.roadmap.brain_service.read_brain_entry` SHALL read the shared Valkey brain index of `repo` only when `devops_cli.ai.rag.scope.can_read_repository(repo)` allows it: `repo` is the task repository of the run (`task_repository()`) or its stored RAG `visibility` is `public`. A refused, absent, or failing visibility lookup SHALL fail closed, return `None` without calling `brain_index_for`, and let `search_brain` fall back to any remembered local result marked `local`.

#### Scenario: Private repository outside the task scope is refused
- **WHEN** a run outside the task scope of `private/repo` calls `_shared_records("private/repo")` or `read_brain_entry("item:7", "private/repo")`
- **THEN** both return `None` and never call `brain_index_for`

#### Scenario: Private task repository and public repository are allowed
- **WHEN** `private/repo` is the task repository of the run, or `acme/widgets` has stored RAG visibility `public`
- **THEN** `_shared_records` returns the stored Valkey entries for that repository
