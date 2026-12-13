# Proposal

## Why

A process that searches a Qdrant collection caches the embedding model of that collection for the life of the process (#9683). When a rebuild writes another model, the cache keeps the old model, so the next search raises a model mismatch error although the collection and the configured model agree. The error tells the user to run `devops ai rag clear --force` and `devops ai rag index --force`, the two commands that the user just ran. Only a restart of the process clears the entry.

## What Changes

- In `_verify_single_collection_for_search` of `src/devops_cli/ai/rag/retriever.py`, read the collection again when the cached model differs from the configured model. Replace the cache entry with the model that the re-read returns, and compare again. Raise the model mismatch error only when the model that the re-read returns still differs from the configured model.
- Add the helper `_models_differ(recorded, configured)`. It returns true only when both models are non-empty and different. The cache-hit branch, the re-read branch and the first read use it.
- Store an empty model and raise no error when the collection that the re-read reads holds no model. This matches the first read.
- Update the docstring of `_verify_single_collection_for_search` to state the re-read.
- Update the test `test_search_checks_the_model_of_a_collection_once_per_process`. Two mismatched searches now read the collection twice, so the test asserts 2 `scroll_points` calls and gets a name that states the re-read.
- Add tests for a rebuild that writes a new model, a later search with the old model, a cleared collection, and two searches with the same model.
- Keep the error message, its exit status, its details and its fix text. No command, option or message under `src/devops_cli/commands/` or `src/devops_cli/lang/` changes, so no generated document changes.

The change alters what a search does after a rebuild, so it carries a spec delta.

## Capabilities

### New Capabilities

- `rag-search-model-check`: how a RAG search compares the embedding model recorded in a Qdrant collection with the configured model, and how it treats a collection that a rebuild changed.

### Modified Capabilities

None.

## Impact

- `src/devops_cli/ai/rag/retriever.py`: `_models_differ`, `_verify_single_collection_for_search` and its docstring.
- `tests/ai/rag/test_embedding_model_compatibility.py`: the renamed test and the new tests.
- `openspec/specs/rag-search-model-check/spec.md`: the new capability, written by the archive of this change.
- No dependency, manifest, workflow or document changes.

## Feasibility

Confirmed against the source at HEAD `d928c041a`:

- `_verify_single_collection_for_search` at `src/devops_cli/ai/rag/retriever.py:273-289` reads the cache at line 280 and raises at line 283 before it reads the collection. It calls `_inspect_collection_model` only after a cache miss at line 286.
- `_inspect_collection_model` at `src/devops_cli/ai/rag/retriever.py:229-237` returns an empty string when the collection has no points or no sample payload. `_collection_has_points` at lines 209-227 answers false when the collection is absent or empty.
- `reset_search_verified_models` at `src/devops_cli/ai/rag/retriever.py:188-190` has no caller under `src/`. `git grep -n reset_search_verified_models -- src tests` prints the definition and `tests/conftest.py:99` only.
- The existing test at `tests/ai/rag/test_embedding_model_compatibility.py:53-70` runs two mismatched searches and asserts one `scroll_points` call. The fix changes that count to 2.
- The fix text of the error is at `src/devops_cli/ai/rag/retriever.py:246-256`, and it names the two commands that the issue reports.
- The issue also calls this the defect class that #9636 fixed. The local issue snapshot names #9636 `feat(rag): scope RAG search by repository and drop legacy layers`, so that analogy is unverified and does not change the plan.

The premise holds: a live process keeps a stale model entry and raises a false mismatch after a rebuild.

## Existing Tool Considered

The alternatives check of 2026-12-13 in the issue body records the verdict `none` and names no tool. Three searches for a maintained library that invalidates a stale embedding-model cache found no relevant tool. The need is one re-read of an in-process cache entry in the retriever of this project. The change builds it in about 25 lines of `src/devops_cli/ai/rag/retriever.py` and 5 tests, at about 10k tokens and about 30 minutes of agent time to build, keep and fix. Internal code deleted: none. The change reuses `_inspect_collection_model` and `_raise_model_mismatch`, which the first read uses now.

The change fits one pull request.
