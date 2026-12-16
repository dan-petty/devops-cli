# Tasks

## 1. Record and clear the job failure class

Kind: behavior. Reads: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/repair.py`, `src/devops_cli/roadmap/job_result.py`, `openspec/specs/roadmap-refine/writes/spec.md`, `openspec/specs/roadmap-refine/proposal/spec.md`, `tests/roadmap/test_roadmap_repair.py`, `tests/roadmap/refine/test_roadmap_refine_job_failure.py`, `tests/roadmap/refine/test_roadmap_refine_job_result.py`, `tests/roadmap/refine/test_roadmap_refine_failure_class.py`. Changes: `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/repair.py`, `tests/roadmap/test_roadmap_repair.py`, `tests/roadmap/refine/test_roadmap_refine_job_failure.py`, `tests/roadmap/refine/test_roadmap_refine_job_result.py`, `tests/roadmap/refine/test_roadmap_refine_failure_class.py`.

- [x] 1.1 Write the failing tests first. In `tests/roadmap/refine/test_roadmap_refine_job_failure.py`: a form check failure records `refine.failure_class` `form_check`; a `missing_source` failure records `refine.failure_class` `none` with `refine.failed_check` `missing_source`; a later successful round clears `refine.failure_class`; a form check failure after a timeout clears `refine.failed_at`, `refine.failed_step` and `refine.failed_class` and records `refine.failure_class` `form_check`. In `tests/roadmap/refine/test_roadmap_refine_job_result.py`: the form check result line holds `class=form_check` and the job record holds `refine.failure_class` `form_check`. In `tests/roadmap/refine/test_roadmap_refine_failure_class.py`: a later failed model call, by timeout and by schema miss, records `refine.failed_class` and clears `refine.failure_class`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_job_failure.py tests/roadmap/refine/test_roadmap_refine_job_result.py tests/roadmap/refine/test_roadmap_refine_failure_class.py` fails on the base
- [x] 1.2 Write the failing repair test first. In `tests/roadmap/test_roadmap_repair.py`: a repair of a stub refine block clears `refine.failure_class` with the other job failure keys
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_repair.py` fails on the base
- [x] 1.3 Add `FAILURE_CLASS = "refine.failure_class"` to `RefineRecordKey` in `src/devops_cli/roadmap/stores/store.py` and name it in the class docstring. Add `RefineRecordKey.FAILURE_CLASS` to `_REFINE_BLOCK` in `src/devops_cli/roadmap/repair.py` and name the key in `openspec/specs/roadmap-repair/spec.md`. In `src/devops_cli/roadmap/refine/refine.py`, add the form check class helper, extend `_clear_failed_marks` to clear `refine.failure_class` when the record holds it, call `_clear_failed_marks` in all failed model call branches of `_record_failure` (spread it BEFORE `_failed_marks(failure)` in the non-item-caused and first item-caused branches, so the new `refine.failed_at`, `refine.failed_step` and `refine.failed_class` stay), write `refine.failure_class` in the failure branch of `_failure_marks`, clear it in the success branch, and update the module and helper docstrings
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_repair.py tests/roadmap/refine/test_roadmap_refine_job_failure.py tests/roadmap/refine/test_roadmap_refine_job_result.py tests/roadmap/refine/test_roadmap_refine_failure_class.py`

## 2. Document the job failure class

Kind: other. Reads: `docs/roadmap/refine.md`. Changes: `docs/roadmap/refine.md`.

- [x] 2.1 Add the `refine.failure_class` row to the job failure table in `docs/roadmap/refine.md`, with the values `form_check` and `none`, and state that a successful round and a failed model call clear it and that `refine.failed_class` remains the class of a failed model call
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- #10237: the GitHub request budget part of #10219 is planned there.
- Pending an agent: run `uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_job_failure.py tests/roadmap/refine/test_roadmap_refine_job_result.py tests/roadmap/refine/test_roadmap_refine_failure_class.py` and post one comment on #10219 with the result.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
