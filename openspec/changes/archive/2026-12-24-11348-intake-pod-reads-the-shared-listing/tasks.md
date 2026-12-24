# Tasks

## 1. Read through the snapshot

- [x] 1.1 Add `test_intake_step_reads_through_the_snapshot_of_the_listing` to `tests/roadmap/test_roadmap_intake_pod.py`, for a batch pass and for a pass with `--item`. It fails when the command opens its store with no listing
- [x] 1.2 Give `intake_listing()` to `get_roadmap_store` in `src/devops_cli/commands/roadmap_step_intake.py`
- [x] 1.3 Correct the paragraph on the pod in `docs/roadmap/intake.md`

## 2. Judge each premise on a fresh record

- [x] 2.1 Add `test_a_pass_reads_each_due_item_again_before_its_verdict` to `tests/roadmap/steps/test_roadmap_step_premise.py`, for an item that a person edits and for an item that closes after the listing. It fails when `run_premise` uses the records of the listing
- [x] 2.2 Read each selected item with `store.item(number, fresh=True)` in `run_premise`, and skip an item that is no longer due
