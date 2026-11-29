# Proposal: Comment when watch row leaves a green draft

## Issue

Closes #7223.

## Why

When `draft_readiness` returns an answer other than `READY` for a green plan draft in `src/devops_cli/roadmap/watch_row.py`, `_ready_plan` records `entry.ready_head` and logs a message, leaving the pull request as a draft with no visible explanation or next step.

## What Changes

- Add `watch_draft_readiness_comment` to `src/devops_cli/lang/en/messages.py` with marker `<!-- devops roadmap draft_readiness -->`, the `draft_readiness` answer, its reason, and a next-step line.
- Update `_ready_plan` in `src/devops_cli/roadmap/watch_row.py` to post or replace the marked comment via `post` on `Target(ctx.repo, pull, client=client)` whenever `readiness.answer is not Answer.READY` and `entry.ready_head != head`.
- Add unit tests in `tests/roadmap/test_roadmap_watch_row.py` covering the initial comment, no duplicate comment on the same head, in-place replacement on a new head, and no comment when `READY`.

## Capabilities

### Modified Capabilities

- `roadmap-watch-row`: Leaving a green plan draft as a draft posts one marked reason comment per head and replaces it in place on subsequent refused heads.

## Impact

- `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/roadmap/watch_row.py`
- `tests/roadmap/test_roadmap_watch_row.py`
