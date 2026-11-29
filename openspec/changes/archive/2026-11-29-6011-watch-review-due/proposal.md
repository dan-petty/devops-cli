# Proposal: #6011

## Why
The review step (`#5969`) scores open bot pull requests, but `watch` does not compute when a pull request is due for review, so no launcher can trigger review Jobs.

## What Changes
- Add `review_head: str = ""` and `fix_checks_result: str = ""` fields to `WatchState` and pure predicate `review_due(state: WatchState) -> bool` in `src/devops_cli/roadmap/steps/watch.py`, preserving all existing `due_steps(state)` outputs.
- Populate `review_head` from `ReviewRecordKey.KEY` and `fix_checks_result` from `FixChecksRecordKey.RESULT` in `src/devops_cli/roadmap/watch_row.py`, and report due pull numbers in `WatchRoundResult.review_due`.
- Defer review Job launching to `#7426` until `devops roadmap step review` adopts the phased runner contract.

## Capabilities
- `roadmap-watch-row`: Compute and report `review_due` pull requests during watch evaluation rounds.

## Impact
- `src/devops_cli/roadmap/steps/watch.py`
- `src/devops_cli/roadmap/watch_row.py`
- `docs/CLUSTER.md`
- `tests/roadmap/steps/test_roadmap_due_steps.py`
- `tests/roadmap/test_roadmap_watch_row.py`

## Feasibility
Confirmed against `src/devops_cli/roadmap/steps/watch.py`, `src/devops_cli/roadmap/watch_row.py`, and `src/devops_cli/roadmap/stores/store.py` (`ReviewRecordKey.KEY` and `FixChecksRecordKey.RESULT`).

## Existing Tool Considered
Alternatives check of 2026-11-24 returned `none`: no external tool covers watch-row review due routing and ledger state (~150 changed lines, ~50k build tokens, ~5k/month maintenance, ~4h elapsed).
