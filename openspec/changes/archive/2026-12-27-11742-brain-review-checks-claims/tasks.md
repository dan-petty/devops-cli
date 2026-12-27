# Tasks

## 1. The files of the head commit

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_evidence.py`, `src/devops_cli/github/client.py`, `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/config/constants.py`.

- [x] 1.1 Write the tests of the names, the modes of the tree, the limits, the private text and the failures of GitHub.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_claims.py` (the tests fail before task 1.2)
- [x] 1.2 Add the reader, the read of the head commit and the limits.
  - Verification: `$ uv run pytest -n 0 tests/github/test_github_client.py tests/roadmap/test_roadmap_limit_classes.py`
- [x] 1.3 Give the limiter of GitHub the end of the run, so that no wait goes past it.
  - Verification: `$ uv run pytest -n 0 tests/github/test_github_rate_limiter.py`

## 2. The classes `due` and `conflict`

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_review.py`, `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_state_metrics.py`, `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/ai/tasks/roadmap_brain_review_due.md`, `src/devops_cli/ai/tasks/roadmap_brain_review_conflict.md`.

- [x] 2.1 Write the tests of the verdicts, the quotes, the slots, the modes and the counter.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_claims.py tests/roadmap/test_brain_review.py`
- [x] 2.2 Add the two classes, their prompts and their verdicts, and use one rule for a due entry in the review and in the gauge.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_claims.py tests/roadmap/test_brain_state_metrics.py`

## 3. The documents

Kind: docs. Changes: `SECURITY.md`, `docs/roadmap/jobs.md`, generated references.

- [x] 3.1 Name the file text in the rule of the hosted models, and the two classes in the rules of the brain entries.
  - Verification: `$ uv run devops docs check`
