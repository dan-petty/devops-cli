# Design

## Decisions
- Add `CommentJob.INHERIT` and map it to `CONST_ROADMAP_INHERIT_COMMENT_MARKER` under existing row `"stage"` in `_SPECS` so `COMMENT_JOBS` keeps the 12-series counter bound (`len(jobs) <= 12`).
- Use `CommentKind.EVENT` with structured `facts` (`from`, `to`, `sources`) so multiple distinct priority raises on one blocker each post cleanly while duplicate identical facts are skipped.

## Rejected alternatives
- Allowlist `inherit.py` in `tests/invariants/test_architectural_invariants.py`: leaves an unmarked job comment outside the registry.
- Introduce a 13th `row` name in `COMMENT_JOBS`: violates the 12-series cap enforced by `tests/roadmap/stores/test_comment_repeat.py`.
