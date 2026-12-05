# Design

## Decisions
- Consume `due_jobs` directly in `watch_row._plan_owned_by_implement` using `roadmap.implement.effort` so the Staged rule lives in one place (`src/devops_cli/roadmap/due.py`).
- Identify App-bot authors via `is_app_bot_author` (`service.github_app.slug` when set, else standard `[bot]`/`app/`/`devops-cli-service` conventions for unconfigured test doubles).
- Store per-pull draft counts as bounded JSON under `WatchRecordKey.CYCLES` (`watch.cycles`) and cap at `CONST_ROADMAP_WATCH_MAX_DRAFT_CYCLES = 3`.
- On the fourth cycle (`watch.cycles >= 3`), route to `DueStep.STOP` with `FailureClass.NO_CHANGE_IN_FIX` (`FailureAction.WAIT`) and emit `ROADMAP_PERSON_CAUSE_INFLOW_TOTAL` (`cause="watch_cycles"`).
- Convert retryable GraphQL hold / rate-limit errors in `mark_ready` / `mark_draft` to `CONST_EXIT_TEMPFAIL` (exit code 75) and roll back ledger updates if the write raises.

## Rejected alternatives
- Re-implementing Staged effort checks inside `watch_row`: rejected because it duplicates `due_jobs` (#5504).
- Acting on `plan/needs-fix` labels: rejected because no writer exists for that label; `review.py` owns `verdict/needs-fix`.
- Direct GraphQL mutations bypassing `gh pr ready`: rejected because `mark_ready` and `mark_draft` already wrap `cli/cli`.
