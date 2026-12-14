# Tasks

## 1. Re-read the recorded model on a mismatch (behavior)

- [x] 1.1 Add the failing tests in `tests/ai/rag/test_embedding_model_compatibility.py`. `test_a_search_accepts_a_collection_rebuilt_with_a_new_model` passes a search with model A, makes the double record model B, passes a search with model B, and asserts 2 `scroll_points` calls and 2 `search_points` calls. `test_a_search_with_the_old_model_after_a_rebuild_raises` then searches with model A and asserts an `EmbeddingsError` that names collection model B and configured model A. `test_two_searches_with_one_model_read_the_collection_once` asserts 1 `scroll_points` call for two searches with model A. `test_a_search_accepts_a_cleared_collection` caches model A, empties the double and asserts that a search with model B raises no `EmbeddingsError`. Rename `test_search_checks_the_model_of_a_collection_once_per_process` to `test_two_mismatched_searches_read_the_collection_twice`, keep its two `EmbeddingsError` assertions, and change its `scroll_points` count from 1 to 2.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_model_compatibility.py -k "search or rebuilt or cleared"`
- [x] 1.2 In `src/devops_cli/ai/rag/retriever.py`, add `_models_differ(recorded, configured)` that returns true only when both models are non-empty and different. In `_verify_single_collection_for_search`, read the cache with `_SEARCH_VERIFIED_MODELS.get(key)`, return when the entry is not `None` and `_models_differ` is false, then call `_inspect_collection_model`, store the result and raise `_raise_model_mismatch` only when `_models_differ` is true. Update the docstring to state the re-read.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_model_compatibility.py -k "search or rebuilt or cleared"`
- [x] 1.3 Run the whole test file of the changed module.
  - Verification: `$ uv run pytest -n 4 tests/ai/rag/test_embedding_model_compatibility.py`

## 2. Run the repository checks (checks)

- [x] 2.1 Run the lint target of the repository.
  - Verification: `$ make lint`
- [x] 2.2 Validate the change.
  - Verification: `$ openspec validate 9683-re-read-the-recorded-model-on --strict`

## Workflow follow-up

- Pending an agent: run `uv run pytest -n 4 tests/ai/rag/test_embedding_model_compatibility.py` after the merge and post in one comment on the item that all tests pass.
- Archive the change with `uv run devops openspec archive 9683-re-read-the-recorded-model-on` after every task is ticked.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
