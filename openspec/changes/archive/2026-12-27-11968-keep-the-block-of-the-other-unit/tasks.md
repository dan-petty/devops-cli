# Tasks

## 1. The store refuses a body made from an older text

Kind: behavior. Changes: `src/devops_cli/exceptions/roadmap.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/lang/en/messages.py`, `tests/support/fakes/roadmap_store.py`.

- [x] 1.1 Write the contract tests of the refusal for the three writes, and of the closed open block. Run them on the GitHub store and on the in-memory store.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/stores/test_roadmap_store_body_with_marks.py` (the tests of the refusal fail before task 1.2)
- [x] 1.2 Compare the text in both stores with `require_same_body`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/stores/test_roadmap_store_body_with_marks.py`
- [x] 1.3 Raise `RoadmapEditLostError` for an edit that the `PATCH` replaced, and regenerate the error catalog.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/stores/test_roadmap_github_store_record_writes.py && uv run devops docs check`

## 2. The two units handle the refusal

Kind: behavior. Changes: `src/devops_cli/roadmap/checkout.py`, `src/devops_cli/roadmap/refine/refine.py`, `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/alternatives_phases.py`.

- [x] 2.1 Write the tests of two units on one item, in both orders, for a round and for the unit in the cluster. They read the check-in, the attempts, the comment, the log line and the next round.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_parallel_body_writes.py tests/roadmap/test_checkout_recovery.py` (the tests fail before task 2.2)
- [x] 2.2 Check in with `changed` and take the attempt back. Give the Item of refine the body of its read. Put the block of the check in the present body.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_parallel_body_writes.py tests/roadmap/test_checkout_recovery.py tests/roadmap/refine/test_roadmap_refine_one_write.py`
- [x] 2.3 Do the same for the write that records a failed job of refine, and let the check raise `RoadmapEditLostError` again. The tests of both fail before the change.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/refine/test_roadmap_refine_covers_check.py tests/roadmap/test_roadmap_parallel_body_writes.py`

## 3. A verdict with no block is due

Kind: behavior. Changes: `src/devops_cli/roadmap/alternatives_due.py`.

- [x] 3.1 Write the tests of an item whose block is gone, before and after the next check, and of the items that no run takes.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_alternatives_due.py` (the test of the block fails before task 3.2)
- [x] 3.2 Add the rule to `check_is_due`. The test fixtures of a recorded check hold its block, as each written check does.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_alternatives_due.py tests/roadmap/test_roadmap_alternatives_pod.py tests/roadmap/test_due_jobs.py`

## 4. The documents

Kind: docs. Changes: `docs/roadmap/alternatives.md`, `docs/roadmap/refine.md`, `docs/roadmap/job-success.md`, `docs/ROADMAP_WORKFLOW.md`.

- [x] 4.1 Say what a refused write does and when a check with no block is due.
  - Verification: `$ uv run devops docs check`

## 5. After the release

- Pending an agent: read that no open item that a round can take holds a verdict in its record and no block in its body. An item with an owner, such as #11901, does not count.
- Pending an agent: count these two lines of the first 7 days in Loki: `Refine did not write #` and `the body changed between the read and the write`. Read that no item has more than one in a row.
