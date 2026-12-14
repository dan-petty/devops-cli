# Proposal: #9677

## Why

Three reads of the Qdrant client decide that a collection does not exist from the words of the error text (#9677): `get_collection_info` (`src/devops_cli/ai/rag/qdrant.py:820`), `delete_collection` (`:942`) and `count_points` (`:1150`). An answer with a status other than 404 whose body holds "404" or "not found" reads as an empty answer, a count of 0, or a deleted collection. A probe of the client against a loopback server that answers 500 with `{"status":{"error":"Service internal error: shard 1404 not found"}}` gave `count_points("missing") == 0` and `get_collection_info("missing") == {}`. `points_intact` (`src/devops_cli/ai/rag/indexer.py:1026`) then reads a project with no point and forces a re-index, and a delete that the store refused reports success to the caller that wants the collection removed.

The cleanup of a removed repository keeps the same fault in a second place. `cleanup_removed_repos` (`src/devops_cli/ai/rag/ingest.py:152`) logs a warning when the delete of the points fails, and then removes the local checkout (`:166`). The points stay in the store with their visibility label, a label `public` keeps them readable by every task, and the pass reports success while the local checkout is already gone.

## What Changes

- `_is_missing_collection` (`src/devops_cli/ai/rag/qdrant.py:419`) already answers "the collection is missing" for both modes: an `UnexpectedResponse` with status 404 through `_is_not_found` (`:90`), and a `ValueError` of exactly that class with the words "not found", which the local mode raises. The scroll reads, `set_payload` and `search_points` use it. The change uses it in `get_collection_info`, `delete_collection` and `count_points`, and removes the three text tests.
- An `UnexpectedResponse` with a status other than 404 raises `QdrantClientError` from each of the three reads. A 404 keeps the result of today: `{}`, `True` and `0`. The local mode keeps its result: `{}` and `0`, and the answer of the client for a delete.
- `cleanup_removed_repos` no longer catches the error of `delete_points_by_project` (`:163`). The delete raises, the checkout of that repository stays, and the pass fails. A later pass deletes the points and then the checkout.
- `serving_qdrant` (`tests/support/fakes/qdrant.py:703`) answers a `DELETE` of a collection, so a test drives `delete_collection` against the real client with a status, as the scroll tests do.
- `ARCHITECTURE.md:236` and the manual `src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md` (item 6) state the rule for each read, and drop the cue of #9677.
- The change alters what a caller of the Qdrant client and of the ingest pass observes, so it carries spec deltas for `rag-access-scope` and `rag-ingest`.

## Criteria

These are the acceptance criteria of #9677. The tasks and the tests map each one.

- A test: a 500 answer whose body holds "404" or "not found" raises `QdrantClientError` from `count_points`, from `get_collection_info` and from `delete_collection`.
- A test: a 404 answer gives `0`, `{}` and `True` from those reads.
- A test: the local mode of the client with a missing collection gives `0` from `count_points` and `{}` from `get_collection_info`.
- A test: a `RuntimeError` or a `KeyError` whose text holds "404 not found" raises `QdrantClientError` from each of the three reads.
- A test: a failed delete of the points of a removed repository raises and keeps the checkout folder, and the pass fails.

## Capabilities

- `rag-access-scope`: ADDED requirements for the count, the info and the delete that decide a missing collection on the HTTP status, and for the local mode of the client.
- `rag-ingest`: ADDED requirement that a failed delete of the points of a removed repository raises and keeps the checkout.

## Impact

- Code: `src/devops_cli/ai/rag/qdrant.py` (`get_collection_info`, `delete_collection`, `count_points`), `src/devops_cli/ai/rag/ingest.py` (`cleanup_removed_repos`).
- Tests: `tests/ai/rag/test_rag_qdrant.py`, `tests/ai/rag/test_rag_ingest.py`, `tests/support/fakes/qdrant.py`.
- Documents: `ARCHITECTURE.md`, `src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md`.
- A read that the store fails now raises instead of answering with a wrong value. `read_project_state` (`indexer.py:1039`) already raises, and `points_intact` (`:1026`) then fails the pass of that repository instead of forcing a re-index. `devops ai rag status` keeps its warning for the collections table: `commands/rag.py:624-629` catches the error of `get_collection_info` and prints "failed to fetch details". Its "Research Collection" line (`:613`) is outside that `try`, so a failed `count_points` there fails the command. `devops ai rag clear` (`:672`) reports the error of the store with its exit status instead of a "cleared" line for a collection that the store did not delete. The research lookup degrades as before: `roadmap/ask_tools.py:43` catches `QdrantClientError`.
- The local mode of the client raises no error for a delete of a collection that is not there: `QdrantLocal.delete_collection` returns `existed` (`qdrant_client/local/qdrant_local.py:960-973`), so the wrapper gives `False`. The change keeps that answer and adds no branch for it.
- The change fits one pull request.

## Feasibility

- `qdrant-client` 1.20.1 is installed (`uv run python -c "import importlib.metadata as m; print(m.version('qdrant-client'))"`). Its `UnexpectedResponse.status_code` holds the status of the answer, which `_is_not_found` (`qdrant.py:90`) already reads.
- `grep -n '"not found" in' src/devops_cli/ai/rag/qdrant.py` gives 4 lines: the local-mode test of the helper (`:428`) and the three reads (`:820`, `:942`, `:1150`). The set that the issue names is those three reads. No other read of the module decides from the text.
- A probe of the client against `tests/support/fakes/qdrant.py` (`serving_qdrant`), with `error_statuses = [500, 500, 500]` and `error_body = '{"status":{"error":"Service internal error: shard 1404 not found"}}'`, printed `count_points -> 0` and `get_collection_info -> {}`. The same probe printed no status for the delete: the fake server has no `do_DELETE`, so the native client got 501.
- A probe of `qdrant_client.QdrantClient(location=":memory:")` printed `count raised builtins.ValueError | Collection missing not found`, `get_collection raised builtins.ValueError | Collection missing not found` and `delete_collection -> False`. The source names the same: `QdrantLocal._get_collection` raises `ValueError(f"Collection {collection_name} not found")` (`qdrant_client/local/qdrant_local.py:227`), which `count` (`:636`) and `get_collection` (`:849`) call, and `delete_collection` returns `existed` (`:960-973`).
- The scroll reads already decide on the status (`_scroll_error`, `qdrant.py:431`, and `tests/ai/rag/test_rag_qdrant.py:746`, `:780`), so the issue writes no new scroll test. `_is_missing_collection` and `_is_not_found` are in the tree, so this change needs no part of #9636.
- `grep -n "501\|do_DELETE" tests/support/fakes/qdrant.py` finds no line, so the fake server has no handler for a `DELETE` and no test reads the answer 501 that the native client gets. The fake can answer a delete of a collection without a change to an existing test.

## Existing Tool Considered

- `qdrant-client` 1.20.1 (Apache-2.0, released and maintained, https://github.com/qdrant/qdrant-client) is the library that the project already uses, and this change adds no other. It gives `UnexpectedResponse.status_code` for a server answer and raises `ValueError` with no status in local mode, so the decision needs the two cases that `_is_missing_collection` already holds. The cost of this change is small: 3 call sites in `qdrant.py`, 1 in `ingest.py`, about 5 tests and 2 documents, about 20,000 tokens and less than one day of elapsed time. A new library covers no part of the cleanup rule.
- The internal code that the change deletes: the text test and the `err_str` local of `get_collection_info` (`qdrant.py:819-820`), of `delete_collection` (`:941-942`) and of `count_points` (`:1149-1150`), and the `try`/`except QdrantClientError` with its warning in `cleanup_removed_repos` (`ingest.py:162-165`).
