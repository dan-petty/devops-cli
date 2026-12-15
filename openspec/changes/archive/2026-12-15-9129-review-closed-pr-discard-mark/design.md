## Context

When `devops roadmap step review` executes `_discard`, it marks `review.discard = <pull>:<head>`, deletes the branch, closes the pull request, and returns the item. If the Job stops after closing the pull request and before finishing the return, `_finish_discard` in `steps/review.py` already handles finishing the discard on a closed pull request — but the watch row only polled open pull requests, so no review Job was launched (#9129).

## Goals / Non-Goals

- **Goals:**
  - Discover closed, unmerged pull requests matching `ReviewRecordKey.DISCARD` (`<pull>:<head>`) during watch rounds and add them to `WatchRoundResult.review_due` / `review_due_details`.
  - Ensure at most one review Job (`review-<pull>-<head>`) starts per pull number and head in both `plan` mode (ledger guard) and `on` mode (409 guard).
- **Non-Goals:**
  - Changing `_finish_discard` in `steps/review.py` or changing how open pull requests are reviewed.

## Decisions

- **Mirror `_check_closed_stage_plans`:** Scan `ctx.store.items()` for `ReviewRecordKey.DISCARD`, check `client.get_pull_status(ctx.repo, pr_number)`, and require `state == "closed"`, `not merged`, and `head_sha == head`.
- **Insert ledger entry for closed PRs in `plan` mode:** Since closed PRs are absent from the open-PR ledger, `_run_review_launcher_round` creates a `WatchLedgerEntry` with `review_head = due.head` when a review Job starts in `plan` mode, preserving single-Job-per-head deduplication across Job TTL expiration.

## Risks / Trade-offs

- **Extra REST read per item holding `review.discard`:** Only items actively in an interrupted discard state hold `review.discard`, so normal rounds make zero extra requests.
