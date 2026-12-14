# Design

## Context

See `proposal.md` for the motivation. This document holds the way that the three reads and the cleanup change, and the proofs of each claim about the code and the library.

## Decisions

### The three reads use the helper of the scroll reads

`_is_missing_collection` (`src/devops_cli/ai/rag/qdrant.py`) answers the question for both modes. It gives `True` for an `UnexpectedResponse` with status 404, through `_is_not_found`, and for a `ValueError` of exactly that class whose text holds "not found". The local client raises that `ValueError`: `QdrantLocal._get_collection` raises `ValueError(f"Collection {collection_name} not found")` (`qdrant_client/local/qdrant_local.py`), and `QdrantLocal.count` and `QdrantLocal.get_collection` call it.

The change replaces the text test of `get_collection_info`, `delete_collection` and `count_points` with `if _is_missing_collection(exc):`, and removes the `err_str` local of each. The issue asks for one new helper; the helper is already in the tree from the scroll work, and the scroll reads (`_scroll_error`) use it. So the change adds no helper, and it adds no branch of its own for the local mode.

`facet` keeps `_is_not_found`: it decides on the 404 status only, and the issue names three reads. A local-mode facet of a missing collection is no part of this change.

### A delete that the store refuses raises

`delete_collection` gives `True` for a 404, because the collection is not there, and raises `QdrantClientError` for each other failure. Today a 500 whose body holds "404" gives `True`, and `devops ai rag clear` (`clear_cmd` in `src/devops_cli/commands/rag.py`) prints "Cleared collection: {coll}" for a collection that the store still holds. After the change that command fails with the error of the store and exits with its status.

### The local mode keeps its own answer for a delete

The local client raises no error for a delete of a collection that it does not hold: `QdrantLocal.delete_collection` returns `existed` (`QdrantLocal.delete_collection` in `qdrant_client/local/qdrant_local.py`), so the wrapper gives `False`. A probe of `QdrantClient(location=":memory:")` printed `delete_collection -> False`. The change keeps that answer. It is no error that reads as success, the issue changes the three reads that decide from the text, and a branch that answers `True` for that case would report a delete that the client did not do. The result is that a server 404 gives `True` and a local delete of a collection that is not there gives `False`. The three callers of the wrapper in `src/` ignore the result: `clear_cmd`, `_index_documents` in `ai/benchmark/gold_set_scorer.py`, and `run_retrieval_eval` in `ai/benchmark/retrieval_eval_runner.py`, which calls it in a `finally`. `grep -rn "\.delete_collection(" src/` finds them and the native call of the wrapper. A refused delete now raises from that `finally` and ends the eval run with the error of the store.

### The cleanup fails the pass after the configured repositories and keeps the checkout

`cleanup_removed_repos` (`src/devops_cli/ai/rag/ingest.py`) drops its `try`/`except QdrantClientError` around `delete_points_by_project` and its warning. The error propagates, so the checkout of that repository stays on disk and the points keep their visibility label until a later pass deletes them. `run_ingest_pass` calls the cleanup before its loop over the repositories and catches `QdrantClientError` there. It adds the error to the same `failures` list as the failures of the repositories, so the loop still gives each configured repository its turn, and the pass then raises `RagIngestError` that names the cleanup. A raise before the loop would stop the visibility rewrite of a configured repository that turned private, and that is the exposure this change closes. The removed repositories after the failed one wait for the next pass, which reads the store again.

The rule follows the writes that already raise: `update_points_visibility` and `write_project_state` raise for the same reason, because a point with the label `public` is readable by every task. A warning would remove the checkout while such a point stays, and the pass would end green.

The exit code follows the rule of the failures of the repositories (#9373): a transient cause of the failed delete, such as a 503 answer, exits 75 so that the retry strategy of `rag-ingest` runs the pass again, and any other cause exits 1.

### The test fake answers a delete of a collection

`serving_qdrant` (`tests/support/fakes/qdrant.py`) has a handler for `GET`, `POST` and `PUT`, and none for `DELETE`. The native client got 501 for a delete, so no test drove `delete_collection` against a status. The change adds `do_DELETE` to the handler and a `True` result for a delete of a collection path in `_served_result`, as its `PUT` case does. No test reads the 501: `grep -n "501\|do_DELETE" tests/support/fakes/qdrant.py` finds no line.

### The documents state the rule for each read

The Missing index bullet of `ARCHITECTURE.md` names the three reads as the ones that still read the words of the answer, with the cue of #9677. The manual `src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md` (item 6) states the rule for a scroll only. The change states the rule for each read and drops the cue.

## Rejected alternatives

- **A status check with no `ValueError` branch.** Rejected: the local mode raises `ValueError("Collection missing not found")` and no `UnexpectedResponse`. A probe of `QdrantClient(location=":memory:")` printed `count raised builtins.ValueError | Collection missing not found` and `get_collection raised builtins.ValueError | Collection missing not found`. The local-mode tests that use `memory_qdrant_client` in `tests/ai/rag/test_rag_qdrant.py` would fail.
- **Keep the text test for the local mode and add the status.** Rejected: that is the defect. A probe of the client against `serving_qdrant` with `error_statuses = [500, 500, 500]` and `error_body = '{"status":{"error":"Service internal error: shard 1404 not found"}}'` printed `count_points -> 0` and `get_collection_info -> {}`.
- **Read the words of the local mode for each read.** Rejected: `_is_missing_collection` already decides by the class of the error, so a second text test in a read would let a `RuntimeError("404 not found")` read as a missing collection. `test_a_scroll_reads_a_missing_collection_from_the_class_of_the_error_not_from_its_words` holds that rule for the scroll reads.
- **Warn and go on in the cleanup, as today.** Rejected: the pass reports success while the points stay in the store with their label, and a label `public` keeps them readable by every task. The pass also removes `repos/<owner>/<name>` before the points are gone, so the store holds points with no local source. A later pass does retry the delete, because the project names come from the store, but no line of the first pass tells the operator that the points stayed.
- **Let the cleanup error leave `run_ingest_pass` before the loop.** Rejected: the error exits 1 for a transient cause, so the retry strategy of `rag-ingest` (exit 75 only) does not retry, and the raise stops the pass before the visibility rewrite of each configured repository.
- **Give `delete_collection` a branch that turns the `False` of the local mode into `True`.** Rejected: the local client answers `False` for a collection that it does not hold and raises nothing, so the wrapper cannot tell that case from an answer that the store gives. The change keeps the answer of the client.
