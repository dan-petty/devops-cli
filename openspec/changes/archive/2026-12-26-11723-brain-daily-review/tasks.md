# Tasks

## 1. The review

Kind: behavior. Changes: `src/devops_cli/roadmap/brain_review.py`, `src/devops_cli/ai/tasks/roadmap_brain_review_entry.md`, `src/devops_cli/ai/tasks/roadmap_brain_review_pair.md`, `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_proposals.py`, `src/devops_cli/config/`.

- [x] 1.1 Write the tests of the cases, the replies, the verdicts, the limits and the modes.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_brain_review.py` (the tests fail before task 1.2)
- [x] 1.2 Add the module, the two prompts, the task `brain_review` of the AI settings, and the constants of the limits.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_limit_classes.py`

## 2. The daily run

Kind: behavior. Changes: `src/devops_cli/commands/roadmap_brain.py`, `src/devops_cli/roadmap/brain_upkeep.py`, `src/devops_cli/roadmap/job_result.py`.

- [x] 2.1 Give the pairs of each scope to one review at the end, under one spend cap, and write its lines to stderr.
  - Verification: `$ uv run pytest -n 0 tests/commands/test_roadmap_brain.py tests/roadmap/test_roadmap_brain_daily.py`

## 3. The telemetry and the alert

Kind: behavior. Changes: `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/roadmap/brain_audit.py`, `src/devops_cli/roadmap/brain_state_metrics.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [x] 3.1 Count the verdicts, prime the series and add the absent rule of the task `review`.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/test_roadmap_brain_daily.py tests/prometheus/test_k8s_monitoring_alerting.py`

## 4. The documents

Kind: docs. Changes: `SECURITY.md`, `docs/roadmap/jobs.md`, `k8s/README.md`, `k8s/devops/workflowtemplate-roadmap-brain.yaml`, generated references.

- [x] 4.1 Name the review, its model and the second part (#11742).
  - Verification: `$ uv run devops docs check`
