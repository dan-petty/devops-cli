# Proposal

## Why

Issue #10219 reports that all refine jobs of a repository failed, and its first criterion requires the job record of a failed refine job to hold the failure class. The result line of a failed refine job holds `class=form_check` or `class=none`, but the job record holds no failure class for a job failure. The job record keeps `refine.failed_class` only for a failed model call, and the spec clears that key when the model call worked. This change records the class of a failed job in a separate key so a later read of the job record can tell how the job failed.

## What Changes

- Add `refine.failure_class` to the refine job record. A job failure that holds a form check records `form_check`. A job failure with no form check records `none`, the same value as the result line.
- Clear `refine.failure_class` when a refine round refines the item and when a later round records a failed model call.
- Keep the current rule that a round whose model call worked clears `refine.failed_at`, `refine.failed_step` and `refine.failed_class`, also when the round ends in a job failure.
- Document `refine.failure_class` in `docs/roadmap/refine.md`.
- The change alters the job record that a later round and an operator observe, so it carries a spec delta. It adds no command, option, dependency or manifest change.

The change fits one pull request. The GitHub request budget part of the issue is not in this change: the issue moves it to #10237.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-refine/writes`: The refine job record records the class of a failed job, clears it on a successful round and on a failed model call, and keeps the clear of the failed model call keys.
- `roadmap-refine/proposal`: A passing proposal also clears `refine.failure_class` with the other job failure keys.
- `roadmap-repair`: A confirmed repair of a stub refine block also clears `refine.failure_class`.

## Impact

- `src/devops_cli/roadmap/stores/store.py`: add the record key.
- `src/devops_cli/roadmap/refine/refine.py`: write and clear the key in the failure marks.
- `src/devops_cli/roadmap/repair.py`: add the key to `_REFINE_BLOCK`, so repair clears it.
- `docs/roadmap/refine.md`: document the key and its values.
- Tests under `tests/roadmap/refine/`: job failure records, result lines, failed model call records and the form check after a timeout.
- No API, dependency, manifest or configuration change.

## Feasibility

Confirmed against the repository at `ce1565227d6b33e909d2827dff51c3484377a8f2`:

- `RefineRecordKey` in `src/devops_cli/roadmap/stores/store.py:157` holds `FAILED_CLASS = "refine.failed_class"` at `store.py:210` and no `FAILURE_CLASS`.
- `_failure_marks` in `src/devops_cli/roadmap/refine/refine.py:7048` clears `refine.failed_at`, `refine.failed_step` and `refine.failed_class` through `_clear_failed_marks` at `refine.py:6980`, and its failure branch at `refine.py:7092` writes `refine.tries`, `refine.failed_check`, `refine.failure` and `refine.rules` only.
- `_failed_check_line` at `refine.py:7507` computes `form_check` or `None` for the result line only. `log_job_result` writes `class=` at `src/devops_cli/roadmap/job_result.py:599` with `none` when the class is `None`.
- The premise holds: a failed job after a working model call has a class on its result line and no class in its job record.

## Existing Tool Considered

No open tool covers the refine job record or its failure taxonomy. The alternatives check of 2026-12-16 records verdict `none`: the searches found only generic rate-limit libraries, which cover neither the job record writer nor the refine budget.

The change builds its own code because the job record keys and the form check set are specific to this repository. Cost: about 10k tokens to build, about 2k tokens per month to keep and fix, and about 2 hours elapsed. The change adds no dependency and deletes no internal code.
