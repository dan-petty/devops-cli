# Design

## Decisions
- Parse the `<!-- devops roadmap release <tag> live -->` header and `Live since <time>` body line written by `release_comments.py` using `_Selection.all_comments` / per-round `cached_comments` so each closed named issue is read at most once per round and open named issues trigger zero comment reads.
- Hold unlive release waits (`open` or `closed` without `Live since`) in `NextStep.BLOCKED` with `RefineRecordKey.BLOCKED_BY`, while distinguishing them in `_blocked_wait_details` via `_suspected_block_text(item.body)` so closed unlive issues keep waiting until `Live since` arrives.
- Record resolved release tags in `RefineRecordKey.RELEASE_TAG` (`refine.release_tag`), pass `release_states` facts into `_proposal_request` when non-empty, and bump `CONST_ROADMAP_REFINE_RULES_SINCE`.

## Rejected alternatives
- **Checking git tags against cluster digest**: rejected because `Change` records hold no commit hash and `release_comments` already posts verified live timestamps.
- **Routing release waits through resolve class `WAIT`**: rejected because `resolve_answer` leaves `WAIT` unanswered.
