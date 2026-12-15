## Why

The watch row (`src/devops_cli/roadmap/watch_row.py`) only inspected open pull requests when building `WatchRoundResult.review_due`. A closed, unmerged pull request whose item held a `review.discard` mark for its head never appeared in `WatchRoundResult.review_due`, so `src/devops_cli/roadmap/review_row.py` never launched a review Job to complete the discard (#9129).

## What Changes

- Add `_collect_closed_discard_reviews` in `src/devops_cli/roadmap/watch_row.py` (invoked in both `_process_poll` and scoped `pull_numbers` rounds) to scan items carrying `ReviewRecordKey.DISCARD` (`<pull>:<head>`), verify via `get_pull_status` that the pull request is closed, unmerged, and still at `<head>`, and append its `ReviewDue` entry to `review_due` and `review_due_details`.
- Persist `review_head` in `watch.json` inside `_run_review_launcher_round` for newly started closed-PR reviews in `plan` mode so repeated rounds do not create duplicate Jobs after Job TTL deletion (matching 409 deduplication in `on` mode).
- Add tests in `tests/roadmap/test_roadmap_watch_row.py` and `tests/roadmap/test_roadmap_review_row.py` covering watch-row discovery, single Job creation, and deduplication across rounds.

## Capabilities

### Modified Capabilities
- `roadmap-watch-row`: Collect closed pull requests with a matching `review.discard` mark into `WatchRoundResult.review_due` and deduplicate their review Jobs.

## Impact

- `src/devops_cli/roadmap/watch_row.py`
- `tests/roadmap/test_roadmap_watch_row.py`
- `tests/roadmap/test_roadmap_review_row.py`
