# Tasks

## 1. Behavior

- [x] 1.1 Wire `DEVOPS_CLI_PROMETHEUS_URL` on `due-review` and `version-review` in `k8s/devops/workflowtemplate-project-review.yaml`
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_due.py`
- [x] 1.2 Advance default due-week scan cursor to the first Monday at or after `now - lookback_days` in `due.py`
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_due.py`
- [x] 1.3 Invoke `generate_review_narrative()` from `run_review()` when AI is configured
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_narrative.py tests/roadmap/project_review/test_review_facts.py`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md` and archive the `roadmap-project-review-schedule` OpenSpec delta
  - Verification: `$ uv run devops docs check`
