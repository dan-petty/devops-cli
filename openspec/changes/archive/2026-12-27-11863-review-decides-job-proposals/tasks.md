# Tasks

## 1. The records of the jobs

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/github/repo_ref.py`.

- [x] 1.1 Write the tests of the title and the `unread` runs of a variant, of two writers of one topic, and of the item in the name of a run.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py tests/github/test_repo_ref.py` (the tests fail before task 1.2)
- [x] 1.2 Read the record again in the write of a run, and read the item from the name of a run.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_store.py tests/github/test_repo_ref.py tests/valkey`

## 2. The class `topic` and the flags

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_jobs.py`, `src/devops_cli/roadmap/brain_review.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/brain_gate.py`, `src/devops_cli/github/repo_ref.py`, `src/devops_cli/ai/tasks/roadmap_brain_review_topic.md`.

- [x] 2.1 Write the tests of the cases, the verdicts, the new entry, a change during the call, the limits and mode `plan`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_job_review.py` (the tests fail before task 2.2)
- [x] 2.2 Add the module of the proposals of jobs, the class, its prompt and the settle.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_job_review.py tests/roadmap/test_brain_claims.py tests/roadmap/test_brain_review.py`

- [x] 2.3 Write the tests of the names of runs in the gate, of a proposal that the store refuses, of the order of the classes and of a text that two items sent. Then add the exception for the link of a run, the order and the count of items.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_gate.py tests/github/test_repo_ref.py tests/roadmap/test_brain_job_review.py`
- [x] 2.4 Write the tests of a title that an approval and a pair did not read, and of a label of an earlier pair. Then check each class against the text that the model read.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_review.py` (the tests of the title fail before the change of `_has_changed`)

## 3. The documents

Kind: docs. Changes: `SECURITY.md`, `docs/roadmap/jobs.md`, `docs/ROADMAP_WORKFLOW.md`, generated references.

- [x] 3.1 Name the lessons of jobs in the rule of the hosted models, and what the review does with the proposals of jobs.
  - Verification: `$ uv run devops docs check`
- Pending an agent: read the `brain_review` lines of the first 7 plan runs after the release, and post the counts of the class `topic` by verdict and reason in one comment on the item.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
