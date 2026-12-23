# Design

## Decisions
1. **Compare against `held[0]` only.** The shared comment stores records newest-first, so `held[0]` is the only record whose timestamp matches the comment's `updated_at`. Checking `held[0]` preserves back-to-back idempotency while promoting any older matching record back to the front when recorded again.

## Rejected alternatives
- **Special-case `ReviewVerdict.DEFECTS` only.** Rejected because checking `held[0]` uniformly is simpler and keeps the invariant that the last written record is always the newest record in the comment.
