# Proposal: #11646

## Why
The review job reads the labels of the pull request in its `prepare` phase and writes the verdict label in its `publish` phase, minutes later. It never reads the labels again (`src/devops_cli/roadmap/steps/review.py:827`). When a person or another agent changes the verdict label between the two phases, three things go wrong:

1. The step writes no label, because `_relabel` compares the verdict it holds with the labels of the `prepare` read (`src/devops_cli/roadmap/steps/review.py:641,644`). Its report line and its reviews still name the label that the step would have written.
2. The step marks the draft ready against the label that the person set: `write_verdict` reads the head and the state again, and never reads the labels (`src/devops_cli/roadmap/steps/review.py:828,855`).
3. The watch row then stops the item with the class `no_change_in_fix` and the text `watch_stop_review` (`src/devops_cli/roadmap/watch_row.py:937-940`), which says that the pull request did not pass its reviews. For a draft whose label disagrees with the record, `review_next` returns `STOP` (`src/devops_cli/roadmap/steps/review_state.py:178-182`) and `_stop_cause` has no cause of its own for it.

The issue #11646 (open) carries the fix. Issue #11524 (closed) and pull request #11549 (closed) hold the evidence: a person replaced `verdict/mergeable` with `verdict/fix-implementation` at 14:17:06 UTC, the `publish` phase posted two reviews and the report named `verdict/mergeable` at 14:20, marked the pull request ready at 14:21:57, and the watch row stopped the item at 14:29:38 UTC with `class=no_change_in_fix`.

## What Changes
- `src/devops_cli/roadmap/steps/review.py`: `write_verdict` compares the verdict labels of the fresh read `now` with those of the `prepare` read `call.status`. When the set differs, it keeps the labels that the pull request holds, posts its reviews and its record, writes no label, and changes neither the draft state (no `mark_ready`, no `mark_draft`). The report `label` and the text of the reviews name the label that the pull request holds. When the set is the same, the step behaves as before, and `_relabel` compares with the fresh labels too.
- `src/devops_cli/roadmap/steps/review_state.py`: one function that reads the verdict label of the pull request against the review record of the head and gives both values when they disagree.
- `src/devops_cli/roadmap/failure.py`: a new class `VERDICT_LABEL_MISMATCH` (`verdict_label_mismatch`) with the action `wait` in `ACTION_BY_CLASS`.
- `src/devops_cli/roadmap/watch_row.py`: `_stop_cause` gives the mismatch stop the new class and a text that names the label and the record, instead of `no_change_in_fix` and `watch_stop_review`.
- `src/devops_cli/lang/en/messages.py`: one new message, `watch_stop_verdict_mismatch`.
- `docs/ROADMAP_WORKFLOW.md`: one row of the failure class table for the new class.

No behavior that a consumer sees stays the same only where the issue allows it: an unchanged label gives the same label, ready mark, record and report, and a mismatched label now gives a stop of its own class and text. There is no compatibility mode.

The change fits one pull request.

## Capabilities
- `roadmap-pr-review`: a new requirement names what the step does when the verdict label changed after the read at the start of the step.
- `roadmap-watch-row`: a new requirement gives a stop whose verdict label disagrees with the review record a class and a text of its own.

## Impact
- `write_verdict` is the one writer of the verdict label, of the ready mark and of the draft mark of a review, so the fix touches no other caller. `run_review` and the phases share it.
- A new class of the failure taxonomy enters `ACTION_BY_CLASS`; `tests/roadmap/test_roadmap_failure.py:579` holds that the table names every class and no other.
- The mismatch stop appears in the stop comment, the `implement.stopped` record of the item, the `stopped` result line of the watch row, and the metric label `class` of the implement failures counter.
- The review step still asks no extra GitHub request: the fresh read `now` of `write_verdict` already holds the labels.

## Feasibility
Each statement of the issue holds in the code of `origin/main` (`4b3c05822`):

- `_relabel` (`src/devops_cli/roadmap/steps/review.py:639-645`) reads `call.status.labels`, which `publish_phase` builds from the state file that `prepare_phase` wrote (`src/devops_cli/roadmap/steps/review_phases.py:567,583`).
- `write_verdict` (`src/devops_cli/roadmap/steps/review.py:827-831`) reads the pull request again into `now` and checks only `now.head_sha` and `now.state`; `now.labels` is read and not used.
- `mark_ready` (`src/devops_cli/roadmap/steps/review.py:855-861`) runs for a mergeable verdict with no test of a verdict label. `mark_ready` itself (`src/devops_cli/roadmap/steps/ready.py:123-151`) tests draft readiness and the head, and no label.
- `review_next` (`src/devops_cli/roadmap/steps/review_state.py:169-182`) returns `STOP` for a draft whose record names the head and whose labels hold a verdict label that is not the sole `verdict/mergeable`: `review_passed` is false and `review_needs_fix` is false.
- `_stop_cause` (`src/devops_cli/roadmap/watch_row.py:937-940`) gives every reviewed stop the class `NO_CHANGE_IN_FIX`, with the text `watch_stop_review` or `watch_stop_unfixed`, and has no test of the label against the record.

**Premise verdict:** holds

## Existing Tool Considered
The alternatives check of the issue body of #11646 records the verdict `none` with the reason that the fix is to the review step of this project and no open library covers an internal race of two phases of one job. The change builds in the project code and deletes none.

The written cost is the one the design of the issue gives: about 25k tokens to build, keep and fix the code until it matches the need, and about 1 hour of elapsed time.
