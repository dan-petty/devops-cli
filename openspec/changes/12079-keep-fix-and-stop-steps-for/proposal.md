# Proposal: #12079

## Why

#12079: a green bot draft with a current-head `defects` review record and a review decision of `ReviewNext.FIX` or `ReviewNext.STOP` gets no due step from `_ready_steps`. The open-defect hold at `src/devops_cli/roadmap/steps/watch.py:506-507` returns `()` before the review branches at `:508-513`, so `due_steps` gives neither `DueStep.FIX_CHECKS` nor `DueStep.STOP`. The hold came in with #11504 closed, and it remains in `origin/main` at `4f8abf526`.

## What Changes

- Limit the `open_defect_lenses` hold in `_ready_steps` to the READY paths: `state.review is None` and `state.review is ReviewNext.READY`. Keep the `_REVIEW_STEPS` branch for `ReviewNext.FIX`, `ReviewNext.STOP` and `ReviewNext.GIVE_UP` unchanged.
- Add tests in `tests/roadmap/steps/test_roadmap_due_steps.py` with a current-head `defects` record for `ReviewNext.FIX`, `ReviewNext.STOP` and `ReviewNext.READY`.
- The change fits one pull request.
- `_ready_steps` is a pure function that `due_steps` and the watch row read. The change alters observed `due_steps` results, so it carries a spec delta for `roadmap-watch-row`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-watch-row`: the requirement "A defects record holds the ready step" applies the hold only to the READY path, so `DueStep.FIX_CHECKS` and `DueStep.STOP` stay due for a head with open defects when no other hold applies.

## Impact

Affected code: `src/devops_cli/roadmap/steps/watch.py` and `tests/roadmap/steps/test_roadmap_due_steps.py`. No change to commands, options, messages, documents, manifests, settings, dependencies or the watch row.

## Feasibility

**Premise verdict:** holds

- `src/devops_cli/roadmap/steps/watch.py:503-513` returns `()` at `:506-507` when `open_defect_lenses` finds a lens, before the `state.review is None`, `ReviewNext.READY` and `_REVIEW_STEPS` branches.
- A probe with `uv run python` on `ReviewRecordsSummary` with one current-head `ReviewRecord` of verdict `ReviewVerdict.DEFECTS` and lens `Persona.CHALLENGER` printed `('challenger',)` from `open_defect_lenses` (`src/devops_cli/github/review_records.py:194-213`).
- `uv run pytest -n 4 tests/roadmap/steps/test_roadmap_due_steps.py` passes on the base with `106 passed` (OpenSpec 2.4.2, uv 0.14.0). The gate test at `tests/roadmap/steps/test_roadmap_due_steps.py:808-837` passes no `review_records`, and the defects test at `:852-873` covers only the READY mark (`review` is `None`).
- The live stall claim is not confirmed in this checkout: `_with_review_records` reads review records only when `DueStep.READY` is in the due steps (`src/devops_cli/roadmap/watch_row.py:570-607`), so the watch row does not pass `review_records` to a state with `ReviewNext.FIX` or `ReviewNext.STOP`. The pure function defect and the acceptance criteria are confirmed, and the change fixes the `_ready_steps` contract.

## Existing Tool Considered

The alternatives check of 2026-12-29 in #12079 gives the verdict `none` and tool `none found`. The need is a small logic fix in the project's own `_ready_steps`; no open library covers `WatchState`, `ReviewNext` and `DueStep`. The build cost is one condition moved in `src/devops_cli/roadmap/steps/watch.py:503-513` and three test cases in `tests/roadmap/steps/test_roadmap_due_steps.py`: about 40 tokens of code and under 1 hour. The change deletes no internal code; it narrows one guard.
