# Delete ten names in src that have no caller

## Why

Closes #6493. Ten names in `src` have no live caller. #4849 removed the last callers of five of them, and #6492 named two more. `git grep -w` in `src` and `tests` found them only in their own definitions and in one test.

## What Changes

- `src/devops_cli/ai/review/pipeline.py`: delete `_VERSION_RANGE_MARKERS` and `_VERSION_WILDCARD`.
- `src/devops_cli/security/vault_lease.py`: delete `_VAULT_AUTH_LOGIN_PATH`.
- `src/devops_cli/ai/rag/embeddings.py`: delete `EmbeddingCost` and `EmbeddingResult`, and keep the Pydantic AI class under the name `PydanticEmbeddingResult`. The imports that only these names used go too.
- `src/devops_cli/config/defaults.py`: delete `DEFAULT_EMBEDDING_PROVIDER_NAME`, `DEFAULT_EMBEDDING_INPUT_TYPE` and `DEFAULT_EMBEDDING_CURRENCY`.
- `src/devops_cli/commands/pr.py`: delete `_run_gh_pr_command` and `_resolve_pr_head_sha`.
- The test `test_embedding_cost_of_a_local_model_is_zero_whatever_its_custom_price` goes, and so does `test_embedding_result_invalid_index_type_and_empty_first`, which only tests the deleted `EmbeddingResult`.
- A parametrized test asserts that `hasattr` is false for each deleted name of its module.

## Capabilities

None: the change deletes private names and one data class with no caller, so it carries no spec delta (`skip_specs`).

## Impact

About 190 lines go. No command, setting or metric changes.

## Feasibility

`git grep -w` for each name on `origin/main` finds the definition only, and `EmbeddingCost` and `EmbeddingResult` only in `embeddings.py` and in two tests of the data class itself. `uv run ruff check` finds no unused import after the deletion, and `mypy --strict` passes on the two changed modules that have symbols.

## Existing Tool Considered

`ruff` (`F401`) and `git grep -w` find the unused names. The change builds no tool: it deletes code.
