# Design

## Context

`write_verdict` of `src/devops_cli/roadmap/steps/review.py:822-882` is the one writer of the verdict label, of the ready mark and of the draft mark of a review call. It reads the pull request again into `now` (`review.py:827`) and checks only `now.head_sha` and `now.state` (`review.py:828`). The labels that `_relabel` compares (`review.py:641,644`) come from `call.status`, which `publish_phase` builds from the state file of the `prepare` phase (`src/devops_cli/roadmap/steps/review_phases.py:567,583`).

`review_state.py` is the one place that reads the review record against the labels: `review_passed` (`review_state.py:110-114`) and `review_needs_fix` (`review_state.py:117-124`). `review_next` (`review_state.py:169-182`) returns `STOP` for a draft whose record names the head and whose labels hold a verdict label other than the sole `verdict/mergeable`. `_stop_cause` of the watch row (`src/devops_cli/roadmap/watch_row.py:914-946`) gives every reviewed stop the class `NO_CHANGE_IN_FIX` (`watch_row.py:938-940`).

## Goals / Non-Goals

**Goals:**
- The step writes no label, and changes no draft state, when the verdict labels changed after the read at the start of the step.
- The report and the reviews of the step name the label that the pull request holds after the write.
- A watch-row stop for a verdict label that disagrees with the review record has its own class and its own text.
- An unchanged verdict label gives the same label, ready mark, record and report as today.

**Non-Goals:**
- No retry of the changed label write: the issue asks the step to keep the label that the person set.
- No change to `mark_ready` or to `draft_readiness`: the guard belongs to the step that decides the verdict.
- No change to `review_next`: its `STOP` is right for a draft that no fix unit repairs; only the class and the text of the stop change.

## Decisions

### Compare the verdict labels of the fresh read with those of the first read
`write_verdict` compares the verdict labels of `now.labels` with those of `call.status.labels`. Both are sets of the names of `VERDICT_LABEL_NAMES` (`src/devops_cli/roadmap/pr_verdict.py:136-138`). The fresh read already holds `now.labels` (`src/devops_cli/roadmap/steps/review.py:827`; `PullStatus` carries `labels`, as `src/devops_cli/roadmap/steps/watch.py:120` reads it), so the step sends no extra request.

Rejected: compare with the verdict of the last review record. `_record` writes the record after the reviews (`src/devops_cli/roadmap/steps/review.py:846-854`), so on the run of the change the record still holds the verdict of the previous head, and it shows no action of a person.

### Keep the labels, and change neither the label nor the draft state, when the set differs
When the two sets differ, `write_verdict` posts its COMMENT reviews and writes `_record` and no label write, no `mark_ready` and no `mark_draft`. The report `label` is the verdict label or labels that `now.labels` holds, comma-separated in name order and empty when the pull request holds none; the reviews name the same string. `_relabel` takes the labels of the fresh read as its argument, so the unchanged case compares the same fresh labels and writes what it writes today.

Rejected: write the verdict label of the step over the label of the person. The issue says that the step keeps the label that was set; a write over it would make the step undo a person's decision on a label that holds the ready mark and the fix round.
Rejected: mark the draft ready and leave the label. That is the second fault of the issue: the ready mark then stands against the label of the person.

### Put the shared helper in `review_state.py`
One new function, `verdict_label_mismatch(record, labels, pull, head, kind)`, gives the held verdict labels and the verdict of the record of `head` when they disagree, and None when the record names another head, holds no verdict, or agrees with the labels. `watch_row.py` already imports `REVIEW_FIX_CHECK` from that module (`watch_row.py:158`), and `review_passed` and `review_needs_fix` in the same module test the same two facts. The kind comes from `state.is_plan` (`src/devops_cli/roadmap/steps/watch.py:118`).

Rejected: read the raw keys of `ReviewRecordKey` in `watch_row.py`. The record-and-label rule would then have two copies, and `review_next` and the stop would drift.

### A new failure class with action `wait`
`FailureClass.VERDICT_LABEL_MISMATCH = "verdict_label_mismatch"` in `src/devops_cli/roadmap/failure.py:91-124`, with `FailureAction.WAIT` in `ACTION_BY_CLASS` (`failure.py:168-200`), and one row in the class table of `docs/ROADMAP_WORKFLOW.md:266-296`. `tests/roadmap/test_roadmap_failure.py:579` holds that the table names every class and no other.

Rejected: reuse `NO_CHANGE_IN_FIX` with a new text. The issue requires a class other than `no_change_in_fix`, and the text of that class (`watch_row.py:939`) is false for this case.
Rejected: reuse `PROVIDER`, the class of the `GIVE_UP` stop (`watch_row.py:931-933`). A provider failure is a retry, not a label that agrees with no record.

### `_stop_cause` decides the mismatch before the reviewed fallback
`_stop_cause` tests the mismatch where it already tests `ReviewNext.GIVE_UP` (`watch_row.py:931`), and returns the new class and `watch_stop_verdict_mismatch` with `{pull}`, `{label}`, `{verdict}`, `{head}`, so the last-round suffix of `_last_round` does not apply. The text tells the person to set the verdict label that the record names, or to comment `implement: retry` so that the head gets new reviews (`review_state.py:132-140,172-176` gives the resumed path).

Rejected: change `ReviewNext` with a member of its own. `_REVIEW_STEPS` (`src/devops_cli/roadmap/steps/watch.py:467-471`) maps `STOP` to `DueStep.STOP` already, and the due step is the same.

## Risks / Trade-offs

- A person who changes the label to ask for a different verdict and leaves it there leaves the item at one stop of class `verdict_label_mismatch` after the watch row reads the record of the review. The stop text names that action, and `implement: retry` gives the head new reviews.
- A pull request that holds no verdict label after a person removes it is no mismatch: `review_next` gives a new review (`review_state.py:177-188`), and the report `label` is empty.
- The new class is one more series label of the implement failures counter and one more row of the stop table of the docs.

## Open Questions

- None. Each open question of the issue body is decided above.
