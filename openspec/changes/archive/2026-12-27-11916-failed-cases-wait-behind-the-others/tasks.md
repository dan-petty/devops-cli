# Tasks

## 1. The failed cases

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_review.py`, `src/devops_cli/roadmap/brain_audit.py`.

- [x] 1.1 Write the tests of the order after a failed try, the second try, the turns, each kind of a failed try, a new text and the record of an older release.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_job_review.py` (the tests fail before task 1.2)
- [x] 1.2 Keep the failed cases in the run record, judge them after the other cases, and count them in the run line.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_job_review.py tests/roadmap/test_brain_claims.py tests/roadmap/test_brain_review.py`

- [x] 1.3 Write the tests of the end of a class after a failed try, of the rest of two classes, of a day of timeouts, of 5 entries that always fail, of the slots and the requests that the failed cases get, and of the records of two repositories. Then end each class after its first failed try.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_job_review.py` (the tests of the end of a class and of the timeouts fail before the change of the code)

## 2. The gaps in the tests of #11863

Kind: tests. Changes: `tests/roadmap/test_brain_job_review.py`, `tests/roadmap/test_brain_claims.py`, `tests/roadmap/test_brain_gate.py`, `tests/github/test_repo_ref.py`.

- [x] 2.1 Write the tests of the own requests of the topics and of the due entries, the count of the items, the item and the hash in an implement name, and the lines beside the link of a run. Put each of the 6 faults into a copy of the code, and see that a test fails.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_job_review.py tests/roadmap/test_brain_claims.py tests/roadmap/test_brain_gate.py tests/github/test_repo_ref.py`

- Pending an agent: read `failed` in the `brain_review_run` lines of the first 7 plan runs after the release, and post the counts in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
