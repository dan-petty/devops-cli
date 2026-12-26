# Tasks

## 1. Publish keeps the label (behavior)

- [x] 1.1 Write the failing test in `tests/roadmap/steps/test_roadmap_review_phases.py`: the label changes between `prepare` and `publish`, and it does not change
  - Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_review_phases.py`
- [x] 1.2 Use the labels of the second read in `write_verdict` of `src/devops_cli/roadmap/steps/review.py`, and keep a label that was set
  - Verification: `$ uv run pytest -n 4 tests/roadmap/steps`
- [x] 1.3 Test that a discard deletes no branch, closes no pull request and returns no item when another label was set
  - Verification: `$ uv run pytest -n 0 tests/roadmap/steps/test_roadmap_review_phases.py -k discards_nothing`

## 2. The stop names the label and the record (behavior)

- [x] 2.1 Write the failing test in `tests/roadmap/test_roadmap_watch_row.py`: a green draft holds another verdict label than its record
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_watch_row.py -k recorded_verdict_names_both`
- [x] 2.2 Add `label_mismatch` to `src/devops_cli/roadmap/steps/review_state.py`, the class `verdict_mismatch` to `src/devops_cli/roadmap/failure.py`, and the text `watch_stop_label`, and use them in `_stop_cause` of `src/devops_cli/roadmap/watch_row.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_watch_row.py tests/roadmap/test_roadmap_failure.py`
- [x] 2.3 Test that a draft with no fix round left keeps the stop of the fix rounds, also with a second verdict label
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_watch_row.py -k names_no_label_mismatch`

## 3. Documents

- [x] 3.1 Add the class to the table of `docs/ROADMAP_WORKFLOW.md`
  - Verification: `$ grep -n 'verdict_mismatch' docs/ROADMAP_WORKFLOW.md`
