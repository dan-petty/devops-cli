# Design

## Context

See `proposal.md` - Why. `_ready_steps` routes a green bot pull request in `src/devops_cli/roadmap/steps/watch.py:503-513`. `_REVIEW_STEPS` maps `ReviewNext.FIX` to `DueStep.FIX_CHECKS`, `ReviewNext.STOP` to `DueStep.STOP` and `ReviewNext.GIVE_UP` to `DueStep.STOP` (`:496-500`). The open-defect hold at `:506-507` runs before each review branch. `due_steps` calls `_ready_steps` only for a bot pull request with `PRVerdict.READY` (`:565-566`).

The watch row reads review records only when `DueStep.READY` is in the due steps (`src/devops_cli/roadmap/watch_row.py:581`). It calls `due_steps` again with the records (`:606-607`). Other guards read the same rule: `watch_row.py:594`, `:1191`, `implement_pull.py:265` and `fix_checks.py:625`.

## Goals / Non-Goals

**Goals:**

- Keep `DueStep.FIX_CHECKS` and `DueStep.STOP` due from a green head with a current-head `defects` record when no other hold applies.
- Keep the `defects` hold on the READY paths (`state.review is None` and `state.review is ReviewNext.READY`).
- Keep `_owner_holds` (`watch.py:441-446`) and the `_REVIEW_STEPS` table (`:496-500`) as the single owners of the owner hold and review decisions.

**Non-Goals:**

- Change `open_defect_lenses` (`src/devops_cli/github/review_records.py:194-213`) or the other callers that hold a draft or a review step.
- Change how the watch row reads review records (`watch_row.py:570-607`).
- Change a command, an option, a message, a document, a manifest or a setting.

## Decisions

### D1: Apply the `open_defect_lenses` hold inside only the two READY branches

Change `_ready_steps` from an unconditional early return to a check in each READY branch:

```python
def _ready_steps(state: WatchState) -> tuple[DueStep, ...]:
    if state.review is None:
        return (
            ()
            if ready_held(state.labels) or open_defect_lenses(state.review_records, state.head_sha)
            else (DueStep.READY,)
        )
    if state.review is ReviewNext.READY:
        return () if open_defect_lenses(state.review_records, state.head_sha) else (DueStep.READY,)
    step = _REVIEW_STEPS.get(state.review)
    return () if step is None or _owner_holds(state) else (step,)
```

A `ReviewNext.FIX`, `ReviewNext.STOP` or `ReviewNext.GIVE_UP` decision therefore reaches the `_REVIEW_STEPS` branch (`watch.py:496-500`, `:512-513`), which still applies `_owner_holds` (`:441-446`). `ReviewNext.REVIEW` and `ReviewNext.WAIT` still get `()` because `step is None`. A `defects` record still holds `DueStep.READY` for `review is None` (`:508-509`) and `ReviewNext.READY` (`:510-511`). `open_defect_lenses` runs at most once per call, because the branches are exclusive.

### D2: Test the pure function with the current-head record

Add a parametrized test beside `test_the_gate_of_the_reviews_decides_the_step_of_a_green_head` (`tests/roadmap/steps/test_roadmap_due_steps.py:808-837`). It builds a green bot draft with `labels=("verdict/mergeable",)`, the head `"a" * 40`, and a `ReviewRecordsSummary` with one `ReviewRecord(head=head, verdict=ReviewVerdict.DEFECTS, lens=Persona.CHALLENGER)`. The test covers:

- `ReviewNext.FIX` gives `(DueStep.FIX_CHECKS,)`.
- `ReviewNext.STOP` gives `(DueStep.STOP,)`.
- `ReviewNext.READY` gives no `DueStep.READY`.

The probe in the proposal confirms that `open_defect_lenses` treats this record as open. The existing `test_a_defects_record_for_the_head_holds_the_ready_step` (`:852-873`) keeps the GitHub API fake path for `review is None`.

## Rejected alternatives

- **Remove the `open_defect_lenses` hold from `_ready_steps`.** This lets a green draft with a current-head `defects` record get `DueStep.READY`, which breaks the requirement "A defects record holds the ready step" (`openspec/specs/roadmap-watch-row/spec.md:676-685`) and the existing test `tests/roadmap/steps/test_roadmap_due_steps.py:852-873`.
- **Change `open_defect_lenses` to ignore records for a review decision.** The function takes only `summary` and `head` (`src/devops_cli/github/review_records.py:194`). Four callers use it to hold a draft or a review step: `watch_row.py:594`, `watch_row.py:1191`, `implement_pull.py:265` and `fix_checks.py:625`. The review decision is not an input, so this would weaken the other guards.
- **Check `state.review not in _REVIEW_STEPS` in the top condition.** It gives the same result, but it splits the READY rule between a top condition and the READY branches. D1 keeps the hold with the READY paths that it protects.

## Risks / Trade-offs

- **Live watch row path.** Today `_with_review_records` reads review records only when `DueStep.READY` is due (`watch_row.py:581`), so the watch row does not pass records with `ReviewNext.FIX` or `ReviewNext.STOP`. The fix changes the `_ready_steps` contract and its tests; it starts no new GitHub read and changes no live step ordering.
- **A held item still stops or skips.** `_owner_holds` (`watch.py:441-446`) still gives `()` for a stopped item, a claimed item, or a pull request with a claim label. `due_steps` still gives `()` for a live unit (`:556-557`).

## Open Questions

None.
