# Design

## Context

See `proposal.md` for the motivation. This document holds the way that the three reads and the cleanup change, and the proofs of each claim about the code and the library.

## Decisions

### The three reads use the helper of the scroll reads

`_is_missing_collection` (`src/devops_cli/ai/rag/qdrant.py:419`) answers the question for both modes. It gives `True` for an `UnexpectedResponse` with status 404, through `_is_not_found` (`:90`), and for a `ValueError` of exactly that class whose text holds "not found" (`:428`). The local client raises that `ValueError`: `QdrantLocal._get_collection` raises `ValueError(f"Collection {collection_name} not found")` (`qdrant_client/local/qdrant_local.py:227`), and `count` (`:636`) and `get_collection` (`:849`) call it.

The change replaces the text test of `get_collection_info` (`qdrant.py:819-820`), of `delete_collection` (`:941-942`) and of `count_points` (`:1149-1150`) with `if _is_missing_collection(exc):`, and removes the `err_str` local of each. The issue asks for one new helper; the helper is already in the tree from the scroll work, and `set_payload` (`:1425`), `search_points` (`:1084`) and the scroll reads (`_scroll_error`, `:431`) use it. So the change adds no helper, and it adds no branch of its own for the local mode.

`facet` keeps `_is_not_found` (`:1132`): it decides on the 404 status only, and the issue names three reads. A local-mode facet of a missing collection is no part of this change.

### A delete that the store refuses raises

`delete_collection` gives `True` for a 404, because the collection is not there, and raises `QdrantClientError` for each other failure. Today a 500 whose body holds "404" gives `True`, and `devops ai rag clear` (`src/devops_cli/commands/rag.py:672`) prints "cleared" for a collection that the store still holds. After the change that command fails with the error of the store and exits with its status.

### The local mode keeps its own answer for a delete

The local client raises no error for a delete of a collection that it does not hold: `QdrantLocal.delete_collection` returns `existed` (`qdrant_client/local/qdrant_local.py:960-973`), so the wrapper gives `False`. A probe of `QdrantClient(location=":memory:")` printed `delete_collection -> False`. The change keeps that answer. It is no error that reads as success, the issue changes the three reads that decide from the text, and a branch that answers `True` for that case would report a delete that the client did not do. The result is that a server 404 gives `True` and a local delete of a collection that is not there gives `False`. Both callers of the wrapper in `src/` (`commands/rag.py:672`, `ai/benchmark/gold_set_scorer.py:171`) ignore the result: `grep -rn "\.delete_collection(" src/` finds them and the native call of the wrapper (`qdrant.py:937`).

### The cleanup fails the pass and keeps the checkout

`cleanup_removed_repos` (`src/devops_cli/ai/rag/ingest.py:152`) drops its `try`/`except QdrantClientError` around `delete_points_by_project` (`:163`) and its warning (`:165`). The error propagates, so the checkout of that repository stays on disk and the points keep their visibility label until a later pass deletes them. The pass calls the cleanup before its loop over the repositories (`:340`), so `run_ingest_pass` raises `QdrantClientError`, and the CLI reports it with the exit status of that error. The removed repositories after the failed one wait for the next pass, which reads the store again.

The rule follows the writes that already raise: `update_points_visibility` (`:170`) and `write_project_state` raise for the same reason, because a point with the label `public` is readable by every task. A warning would remove the checkout while such a point stays, and the pass would end green.

A transient cause of the failed delete exits 1, not 75: `run_ingest_pass` builds its `RagIngestError` from the failures of the repositories (`:387-392`), and a cleanup failure names no repository. The scheduled pass runs again, and the checkout is still there.

### The test fake answers a delete of a collection

`serving_qdrant` (`tests/support/fakes/qdrant.py:703`) has a handler for `GET`, `POST` and `PUT` (`:745-753`), and none for `DELETE`. The native client got 501 for a delete, so no test drove `delete_collection` against a status. The change adds `do_DELETE` to the handler and a `True` result for a delete of a collection path in `_served_result` (`:663`), as its `PUT` case does. No test reads the 501: `grep -n "501\|do_DELETE" tests/support/fakes/qdrant.py` finds no line.

### The documents state the rule for each read

`ARCHITECTURE.md:236` names the three reads as the ones that still read the words of the answer, with the cue of #9677. The manual `src/devops_cli/ai/knowledge_base/devops_cli/libraries/qdrant_client.md` (item 6) states the rule for a scroll only. The change states the rule for each read and drops the cue.

## Rejected alternatives

- **A status check with no `ValueError` branch.** Rejected: the local mode raises `ValueError("Collection missing not found")` and no `UnexpectedResponse`. A probe of `QdrantClient(location=":memory:")` printed `count raised builtins.ValueError | Collection missing not found` and `get_collection raised builtins.ValueError | Collection missing not found`. The local-mode tests (`tests/ai/rag/test_rag_qdrant.py:29`, `:818`) would fail.
- **Keep the text test for the local mode and add the status.** Rejected: that is the defect. A probe of the client against `serving_qdrant` with `error_statuses = [500, 500, 500]` and `error_body = '{"status":{"error":"Service internal error: shard 1404 not found"}}'` printed `count_points -> 0` and `get_collection_info -> {}`.
- **Read the words of the local mode for each read.** Rejected: `_is_missing_collection` already decides by the class of the error (`qdrant.py:428`), so a second text test in a read would let a `RuntimeError("404 not found")` read as a missing collection. The test at `tests/ai/rag/test_rag_qdrant.py:818` holds that rule for the scroll reads.
- **Warn and go on in the cleanup, as today.** Rejected: the pass reports success while the points stay in the store with their label, and a label `public` keeps them readable by every task. The pass also removes `repos/<owner>/<name>` (`ingest.py:167`) before the points are gone, so the store holds points with no local source. A later pass does retry the delete, because the project names come from the store (`ingest.py:158`), but no line of the first pass tells the operator that the points stayed.
- **Wrap the cleanup error in `RagIngestError` with exit 75 for a transient cause.** Rejected: that error is built from the failures of the repositories (`ingest.py:387-392`), and the cleanup names no repository. The scheduled pass retries, and the checkout stays, so no work is lost.
- **Give `delete_collection` a branch that turns the `False` of the local mode into `True`.** Rejected: the local client answers `False` for a collection that it does not hold and raises nothing (`qdrant_local.py:960-973`), so the wrapper cannot tell that case from an answer that the store gives. The change keeps the answer of the client.
