# Tasks

## Criteria

- A test: a 500 answer whose body holds "404" or "not found" raises `QdrantClientError` from `count_points`, from `get_collection_info` and from `delete_collection`.
- A test: a 404 answer gives `0`, `{}` and `True` from those reads.
- A test: the local mode of the client with a missing collection gives `0` from `count_points` and `{}` from `get_collection_info`.
- A test: a failed delete of the points of a removed repository raises and keeps the checkout folder, and the pass fails with exit 75 for a transient cause and exit 1 otherwise, after each configured repository got its turn.

## 1. The three reads decide a missing collection on the HTTP status

Kind: behavior.

- [x] 1.1 Add the failing tests to `tests/ai/rag/test_rag_qdrant.py`, with the support that they need in `tests/support/fakes/qdrant.py`. Give `serving_qdrant` a `do_DELETE` that calls `_answer("DELETE")`, and a `True` result for a `DELETE` of a collection path in `_served_result`, as its `PUT` case does, so a test can drive `delete_collection` with a status. Then: `test_a_read_of_a_missing_collection_decides_on_the_status_and_not_on_the_words` answers 500 with a body that says "not found" and "404" to `count_points`, `get_collection_info` and `delete_collection`, and each raises `QdrantClientError`. `test_a_read_of_a_missing_collection_gives_its_missing_result_for_a_404` answers 404 and expects `0`, `{}` and `True`. `test_a_count_and_an_info_of_a_missing_collection_in_local_mode_give_their_missing_result` runs `count_points("missing")` and `get_collection_info("missing")` on the `memory_qdrant_client` fixture and expects `0` and `{}`. `test_a_read_reads_a_missing_collection_from_the_class_of_the_error_not_from_its_words` raises a `RuntimeError` and a `KeyError` whose text says "404 not found" from `_RaisingNative`, extended with `count`, `get_collection` and `delete_collection`, and each of the three reads raises `QdrantClientError`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/ai/rag/test_rag_qdrant.py -k "a_read_of_a_missing_collection or a_count_and_an_info_of_a_missing_collection or a_read_reads_a_missing_collection"`
- [x] 1.2 In `src/devops_cli/ai/rag/qdrant.py`, replace the text test of `get_collection_info`, of `delete_collection` and of `count_points` with `if _is_missing_collection(exc):`, and remove the `err_str` local of each. Name the reads that use it in the docstring of `_is_missing_collection`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/ai/rag tests/commands/test_ai_rag_commands.py tests/ai/research/test_research_store.py`
  - Verification: `$ ! git grep -n "err_str" -- src/devops_cli/ai/rag/qdrant.py | grep -E "not found|404"`

## 2. A failed delete of the points keeps the checkout of a removed repository

Kind: behavior.

- [x] 2.1 Rewrite `test_cleanup_removed_repos_qdrant_error` (`tests/ai/rag/test_rag_ingest.py`) as `test_a_failed_delete_of_the_points_keeps_the_checkout_of_a_removed_repository`: `pytest.raises(QdrantClientError, match="delete failed")` around `cleanup_removed_repos`, and the folder `repos/owner/old-repo` still exists after the call. Add `test_a_pass_whose_cleanup_fails_still_indexes_the_configured_repositories`: a `FakeQdrantClient` whose `delete_points_by_project` raises `QdrantClientError`, points of `owner/gone`, `service.repos` that lists only `owner/kept`, and a checkout folder `repos/owner/gone`. `run_ingest_pass(settings=settings, data_dir=rag_dir, indexer=indexer)` indexes `owner/kept`, raises `RagIngestError` with exit 75 for a transient cause and exit 1 otherwise, and the folder stays.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/ai/rag/test_rag_ingest.py -k "keeps_the_checkout"`
- [x] 2.2 In `src/devops_cli/ai/rag/ingest.py`, remove the `try`/`except QdrantClientError` and its warning from `cleanup_removed_repos`, so that the error of `delete_points_by_project` propagates before the checkout is removed. Update the docstring: a failed delete raises and the checkout stays. In `run_ingest_pass`, catch that error around the cleanup and add it to `failures`, so the pass finishes and the exit code follows the rule of the failures.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/ai/rag/test_rag_ingest.py tests/commands/test_ai_rag_commands.py`

## 3. The documents state the rule for each read

Kind: other.

- [x] 3.1 In the Missing index bullet of `ARCHITECTURE.md`, replace "`count_points`, `get_collection_info` and `delete_collection` still read the words of the answer (#9677)." with the rule of each read: a 404 gives `0` from `count_points`, `{}` from `get_collection_info` and `True` from `delete_collection`, and each other failure raises `QdrantClientError`. A `ValueError` of the local mode counts for the count and the info. Drop the cue of #9677.
  - Verification: `$ ! git grep -n "#9677" ARCHITECTURE.md src/devops_cli/ai/knowledge_base/`
  - Verification: `$ uv run devops docs check`
- [x] 3.2 In `src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md`, item 6, state that each read of the client decides on the HTTP 404 status, and that `count_points` and `get_collection_info` accept the `ValueError` of the local mode.
  - Verification: `$ git grep -n "count_points" src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9677-decide-a-missing-collection-by-http`.
- Pending an agent: run `uv run pytest -n 4 -q tests/ai/rag/test_rag_qdrant.py tests/ai/rag/test_rag_ingest.py` on `main` after the merge, and post one comment on #9677 with the count of the passed tests and the name of each new or changed test that it ran.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
