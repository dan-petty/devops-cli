# Design: Fresh Read in Closed-Issue Label Clear (#7945)

## Context

Other callers in `src/devops_cli/roadmap/status_sync.py` (`sync_status`, `_read_back`) already pass `fresh=True` to `store.issue(...)` because mutations from outside the Service can leave the brain cache stale for up to 3600 s (`DEFAULT_BRAIN_ISSUE_MAX_AGE_SECONDS`). `clear_closed_labels` previously called `store.issue(number)` without `fresh=True`.

## Decision

Change `store.issue(number)` in `clear_closed_labels` to `store.issue(number, fresh=True)`. Leave `docs/adr/0042` unchanged because its body is hash-locked (`tests/invariants/test_adr_records.py`) and its `Status History` already records that the Service owns closed-issue label clearing.

## Alternatives Considered

- Shortening the brain cache TTL: still serves stale entries within the shortened TTL and slows unrelated reads.
- Editing the accepted ADR body: forbidden by `docs/adr/README.md` and `tests/invariants/test_adr_records.py`.
