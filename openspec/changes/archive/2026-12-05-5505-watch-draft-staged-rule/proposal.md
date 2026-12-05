# Proposal: #5505

## Why
The watch row could mark a plan pull request ready while the implement job continued on the same branch (`#4078`). It also left a ready bot pull request open for review after a required check failed or a merge conflict appeared instead of moving it back to draft up to a bounded cycle cap.

## What Changes
- Consume `due_jobs` (`#5504`) in `watch_row` so Staged items in `roadmap.implement.effort` stay draft for `implement` and skip ready requests, while plans outside the effort pass mark ready for G1.
- Add `DueStep.DRAFT` (`draft`), `WatchRecordKey.CYCLES` (`watch.cycles`), `watch_cycles`, `increment_watch_cycles`, and `is_app_bot_author` in `watch.py` / `store.py`.
- Convert ready App-bot pull requests to draft (`mark_draft` -> `gh pr ready --undo` / `convertPullRequestToDraft`) on failed required checks or merge conflicts, leaving pull requests of persons ready, capping cycles at 3 (`CONST_ROADMAP_WATCH_MAX_DRAFT_CYCLES`), and stopping on the fourth cycle with a `FailureAction.WAIT` (`Blocked`) record and `watch_cycles` inflow metric.
- Classify retryable ready/draft write errors in `ready.py` with exit code `75` (`CONST_EXIT_TEMPFAIL`) and propagate `exc.exit_code` from `roadmap step watch` / `roadmap step ready`.
- Document the Staged rule, the draft route, `watch.cycles`, and the G1 limit in `docs/ROADMAP_WORKFLOW.md` and enforce them in `tests/invariants/test_roadmap_workflow_doc.py`.

## Capabilities
- `roadmap-watch-row`

## Impact
- `src/devops_cli/config/constants.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/steps/ready.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/commands/roadmap_step_watch.py`, `src/devops_cli/commands/roadmap_step_ready.py`, `docs/ROADMAP_WORKFLOW.md`

## Feasibility
Verified against `src/devops_cli/roadmap/due.py` (`due_jobs`), `src/devops_cli/roadmap/steps/watch.py` (`DueStep`, `verdict`), `src/devops_cli/roadmap/steps/ready.py` (`mark_ready`, `mark_draft`), and `src/devops_cli/roadmap/watch_row.py`. Dependencies `#5504`, `#5024`, and `#5020` are closed.

## Existing Tool Considered
`cli/cli` (`https://github.com/cli/cli`), MIT, maintained, in-use (`gh pr ready` and `gh pr ready --undo` invoke GraphQL `markPullRequestReadyForReview` and `convertPullRequestToDraft`). Repository policy (`due_jobs` check, bot login check, 3-cycle cap, `[skip ci]` guard) sits cleanly in `watch.py` and `watch_row.py`.
