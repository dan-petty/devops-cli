# Design: Scope brain_search shared index reads by repository

## Context

RAG chunk searches enforce `visibility == "public" OR project_name == task_repository()` via `devops_cli.ai.rag.scope`, but `brain_service._shared_records` and `brain_service.read_brain_entry` opened `brain_index_for(repo)` for any requested `repo`.

## Decisions

1. Export `repository_visibility(repo)` and `can_read_repository(repo)` from `src/devops_cli/ai/rag/scope.py` so chunk search and brain index reads share one visibility source (Qdrant RAG point `visibility` + `task_repository()`).
2. Fail closed when RAG is disabled without a Qdrant client override, when Qdrant is unreachable, when no visibility is stored, or when the access check raises.
3. Call `_can_read_shared_index(repo)` before `brain_index_for(repo)` in both `_shared_records` and `read_brain_entry`, returning `None` on refusal so `search_brain` falls back to its local tier and skips Valkey calls.
