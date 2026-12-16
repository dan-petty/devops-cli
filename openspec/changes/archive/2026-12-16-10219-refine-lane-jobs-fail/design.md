# Design

## Context

See `proposal.md` for the motivation and `specs/roadmap-refine/writes/spec.md`, `specs/roadmap-refine/proposal/spec.md` and `specs/roadmap-repair/spec.md` for the required behavior.

The refine job record uses `RefineRecordKey` in `src/devops_cli/roadmap/stores/store.py:157`. It holds `refine.failed_class` at `store.py:210` for the class of a failed model call. `_failed_marks` at `src/devops_cli/roadmap/refine/refine.py:6970` writes `refine.failed_at`, `refine.failed_step` and `refine.failed_class`. `_clear_failed_marks` at `refine.py:6980` clears those keys when the record holds them. `_failure_marks` at `refine.py:7048` clears them for a round whose model call worked, and its failure branch at `refine.py:7092` records `refine.tries`, `refine.failed_check`, `refine.failure` and `refine.rules` without a failure class. `_failed_check_line` at `refine.py:7507` computes `form_check` from `_FORM_CHECKS` at `refine.py:7502` for the result line only. `log_job_result` writes `class=` with `none` when the class is `None` at `src/devops_cli/roadmap/job_result.py:599`.

## Goals / Non-Goals

**Goals:**
- Record the class of a failed refine job in `refine.failure_class`, with the same value as the result line.
- Clear `refine.failure_class` when a round refines the item or records a failed model call.
- Keep the failed model call keys and wait behavior unchanged.

**Non-Goals:**
- Change the result line format or the failure taxonomy.
- Change the retry wait, the inbox or `devops roadmap explain`.
- Add the GitHub request budget part of #10219, which is moved to #10237.
- Migrate records written before this change.

## Decisions

### D1. Add a separate `refine.failure_class` key

Add `FAILURE_CLASS = "refine.failure_class"` to `RefineRecordKey` in `src/devops_cli/roadmap/stores/store.py`. Keep `FAILED_CLASS = "refine.failed_class"` for a failed model call.

Evidence: `_failed_lately` at `src/devops_cli/roadmap/refine/refine.py:4546` reads `refine.failed_class` with `refine.failed_at` to compute the retry wait. The requirement "A round whose model call worked clears the failed class" at `openspec/specs/roadmap-refine/writes/spec.md:289` requires a round with a working model call to clear `refine.failed_class`. A failed job after a working model call must clear that key, so it cannot also hold the job failure class.

Rejected: write the job failure class into `refine.failed_class`. It contradicts the clear rule and mixes the job failure class with the wait key of a failed model call.

### D2. Use one form check predicate for the record and the result line

Add one helper in `src/devops_cli/roadmap/refine/refine.py` that returns `FailureClass.FORM_CHECK.value` when `_FORM_CHECKS.intersection(failure.checks)` is non-empty and `"none"` otherwise. Use it in `_failure_marks`. `_failed_check_line` calls the new helper for its `has_form_check` value, so one predicate exists. `_FORM_CHECKS` at `refine.py:7502` holds `acceptance_criteria`, `problem_statement` and `existing_tool`, and `_failed_check_line` at `refine.py:7518` uses the same intersection.

Rejected: leave `refine.failure_class` empty when a job failure has no form check. The record then cannot tell a failure with no class from a record that holds no class. The result line already writes `none` at `job_result.py:599`.

### D3. Clear the job failure class with the failed model call keys

Extend `_clear_failed_marks` at `refine.py:6980` to include `refine.failure_class` when the record holds it. The helper already returns a mark only for keys present in `item.job_record`, so a first failure writes no extra key. Use the helper in all places that record a failed model call in `_record_failure` at `refine.py:7008`: the non-item-caused branch at `refine.py:7026`, the first item-caused branch at `refine.py:7032`, and the second item-caused branch at `refine.py:7039` (which already calls it). In the non-item-caused branch and in the first item-caused branch, spread `_clear_failed_marks(item)` BEFORE `_failed_marks(failure)`. `_clear_failed_marks` returns `None` for `refine.failed_at`, `refine.failed_step` and `refine.failed_class` when the record holds them, so the wrong order overwrites the new marks. With the right order, the write clears `refine.failure_class` and `refine.failed_at`, `refine.failed_step` and `refine.failed_class` keep the new values. As an alternative, clear only `refine.failure_class` in these branches.

The job record also has a repair path. `_REFINE_BLOCK` at `src/devops_cli/roadmap/repair.py:73` lists the job failure keys (`refine.tries`, `refine.failed_check`, `refine.failure`) that `devops roadmap repair` clears for a stub reply. Add `RefineRecordKey.FAILURE_CLASS` to `_REFINE_BLOCK`, so repair leaves no stale job failure class.

A placeholder failure still writes no marks, as the requirement "A failed model call records its class and waits" states at `openspec/specs/roadmap-refine/writes/spec.md:250`.

### D4. Record the class in the job failure marks and clear it on success

In `_failure_marks` at `refine.py:7048`:
- The success branch at `refine.py:7077` spreads `cleared` from `_clear_failed_marks`, so extending that helper clears `refine.failure_class`.
- The failure branch at `refine.py:7092` spreads `cleared` and then sets `RefineRecordKey.FAILURE_CLASS` to the class from D2. The `cleared` entry clears an old value first, and the new value is the last entry for the key.

A round whose model call worked still clears `refine.failed_at`, `refine.failed_step` and `refine.failed_class` in both branches, as required by the spec at `openspec/specs/roadmap-refine/writes/spec.md:289`.

## Risks / Trade-offs

- **Old records have no `refine.failure_class`.** A reader treats the key as absent until a new round writes it. No migration is needed, and selection and wait logic read only `refine.failed_*`.
- **Exact mark writes in tests.** `_clear_failed_marks` emits a key only when `item.job_record` holds it, so first-round failures write the same keys as before. Tests that assert the exact marks of a first failure stay valid.
- **Two keys can look similar.** `refine.failed_class` is the class of a failed model call and sets the wait; `refine.failure_class` is the class of a failed job. The documentation and the `RefineRecordKey` docstring name both.

## Migration Plan

No data migration. The change adds one optional job record key and one documentation row. After the merge, each new failed refine job writes the key.

## Open Questions

None.
