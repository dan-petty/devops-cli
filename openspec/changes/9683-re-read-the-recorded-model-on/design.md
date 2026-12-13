# Design

## Context

`SemanticRetriever.search` calls `_verify_collections_for_search` before it embeds the query (`src/devops_cli/ai/rag/retriever.py:357-364`). That function calls `_verify_single_collection_for_search` for each collection. The cache `_SEARCH_VERIFIED_MODELS` is a module-level dict keyed by the server label, a digest of the server URL and the collection name (`src/devops_cli/ai/rag/retriever.py:185`, `src/devops_cli/ai/rag/retriever.py:261-270`).

On a cache hit, `_verify_single_collection_for_search` compares the cached model with the configured model and raises before it reads the collection (`src/devops_cli/ai/rag/retriever.py:280-284`). On a cache miss, it calls `_inspect_collection_model`, stores the result and compares (`src/devops_cli/ai/rag/retriever.py:286-289`). The read sends one `get_collection_info` call and one `scroll_points` call (`src/devops_cli/ai/rag/retriever.py:209-237`).

The clear and index commands are separate CLI commands (`src/devops_cli/commands/rag.py:475-477`, `src/devops_cli/commands/rag.py:68-70`). They run in another process, so they cannot clear the dict of a process that searches.

## Goals / Non-Goals

**Goals:**

- A search in a live process accepts a collection that a rebuild changed to another model.
- A search keeps the cache for the common case and adds no collection read when the cached model matches.
- The model mismatch error still stops a search when the collection and the configured model differ.

**Non-Goals:**

- Remove the cache or read the collection on every search.
- Clear the cache from another process.
- Expire a cache entry after a time limit.
- Change the error message, its exit status or its fix text.
- Remove `reset_search_verified_models`. The fixture at `tests/conftest.py:99` calls it between tests.

## Decisions

### Re-read the collection on a mismatch and compare again

Replace the early raise on a cache hit with this flow:

1. Read the cached model with `_SEARCH_VERIFIED_MODELS.get(key)`.
2. Return when the cache holds an entry and the cached model does not differ from the configured model.
3. Read the collection with `_inspect_collection_model`, store the result in the cache and compare again.
4. Raise `_raise_model_mismatch` only when the model that the re-read returns still differs.

A cache miss takes step 3 as it does now. A cache hit whose models differ takes one read and then either returns or raises. A cache hit whose models match returns with no read. The function stays at a cyclomatic complexity of 3 and 1 level of nesting.

### Add `_models_differ`

```python
def _models_differ(recorded: str, configured: str) -> bool:
    """Whether both models are non-empty and different."""
    return bool(recorded and configured and recorded != configured)
```

The condition `recorded and configured and recorded != configured` appears in the cache-hit branch and in the first-read branch today (`src/devops_cli/ai/rag/retriever.py:282`, `src/devops_cli/ai/rag/retriever.py:288`). The re-read adds a third use. One helper keeps the three uses equal and keeps the check under the complexity limit of AGENTS.md.

### Store an empty model as the first read does

`_inspect_collection_model` returns `""` when the collection has no points or no sample payload (`src/devops_cli/ai/rag/retriever.py:229-237`). The change stores that value. `_models_differ` returns false for an empty model, so the search raises no error. This is the behavior of a first read of an empty collection today (`src/devops_cli/ai/rag/retriever.py:286-289`).

### Keep `reset_search_verified_models`

The function has no caller under `src/`, but the fixture at `tests/conftest.py:99` calls it between tests. Without it, a model cached by one test changes the result of the next test. The change adds no product caller and removes the function.

## Rejected alternatives

### Remove the cache and read the collection on each search

Each read sends one `get_collection_info` call and one `scroll_points` call (`src/devops_cli/ai/rag/retriever.py:209-237`). Every search would pay two extra requests to Qdrant to repair a rare rebuild case. The cache key at `src/devops_cli/ai/rag/retriever.py:261-270` exists to avoid those requests.

### Call `reset_search_verified_models` from the clear and index commands

`reset_search_verified_models` clears the module-level dict of the process that calls it (`src/devops_cli/ai/rag/retriever.py:188-190`). The clear and index commands are separate CLI commands (`src/devops_cli/commands/rag.py:475-477`, `src/devops_cli/commands/rag.py:68-70`), so their call cannot clear the dict of a long-lived process that searches.

### Expire a cache entry after a time limit

`_verify_single_collection_for_search` reads no clock today (`src/devops_cli/ai/rag/retriever.py:273-289`). A time limit gives a false mismatch until the limit passes, and it adds a clock and a setting to a check that one re-read settles at once.

## Risks / Trade-offs

- A search whose cached model differs sends one more `scroll_points` call before it raises or accepts. That search fails today, so the extra call changes no successful search.
- A process that searches a cleared collection before the index run caches an empty model and compares no later model, because an empty model never differs. A first read of an empty collection has the same behavior today (`src/devops_cli/ai/rag/retriever.py:229-237`), and this change does not widen it.
- A rebuild that writes points between the re-read and the search can still give a stale result. One re-read is not atomic with the search. The issue asks for one re-read, and this change does not add a lock or a retry loop.

## Open questions

None.
