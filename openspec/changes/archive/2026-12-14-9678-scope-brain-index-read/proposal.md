# Scope the brain_search shared index read by repository

## Why

The `brain_search` tool and `devops brain search`/`show` read the shared Valkey brain index (`_shared_records` and `read_brain_entry` in `src/devops_cli/roadmap/brain_service.py`) without checking repository visibility, so a run for a public repository can read private repository metadata (#9678).

## What Changes

- Add `repository_visibility` and `can_read_repository` to `src/devops_cli/ai/rag/scope.py`, applying the same visibility rule as RAG chunk searches (`repo == task_repository()` or stored RAG `visibility == "public"`), failing closed when visibility is absent or unreadable.
- Gate both `_shared_records` and `read_brain_entry` in `src/devops_cli/roadmap/brain_service.py` on `_can_read_shared_index(repo)` before calling `brain_index_for(repo)`.
- Keep local tier fallback behavior when a shared index read is refused.
- Add unit tests in `tests/roadmap/test_brain_service.py` covering private refusal, private task-repo access, public cross-task access, fail-closed errors, local tier fallback, and `read_brain_entry` refusal.

## Existing Tool Considered

Reuses the existing RAG access scope module (`src/devops_cli/ai/rag/scope.py`) and stored Qdrant visibility payload; no external library covers repository-scoped Valkey index gating.

## Impact

- `src/devops_cli/ai/rag/scope.py`
- `src/devops_cli/roadmap/brain_service.py`
- `tests/roadmap/test_brain_service.py`, `tests/commands/test_brain_commands.py`
- `openspec/specs/rag-access-scope/spec.md`
