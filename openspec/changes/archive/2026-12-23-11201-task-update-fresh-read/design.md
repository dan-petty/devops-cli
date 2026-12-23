# Design

## Decisions
1. **Pass `fresh=True` at both cached `write_issue_body` callers.** `task_publish._run_action` and `repair._repair_one` both rewrite the full issue body from the fetched object. Passing `fresh=True` bypasses the 3600 s brain cache before rebuilding the body.
2. **Leave already-live callers unchanged.** `consolidate_apply._apply_merge` calls `store.read_issue_body` (which calls `_require_issue` directly), and `service_onboard` reads directly from `session.rest("GET", ...)`.

## Rejected alternatives
- **Change `fresh=True` to the default on `store.issue` and `store.item`.** Rejected because read-only roadmap rows intentionally use the shared brain cache to save GitHub API quota.
