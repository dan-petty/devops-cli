# Tasks

## 1. Behavior

- [x] 1.1 Add `scipy==1.18.1` direct dependency in `pyproject.toml` and write failing tests for `signal_link`, `effect`, `version_compare`, paged reads, and `--since-version`
  - Verification: `$ uv run pytest tests/roadmap/test_signal_link.py tests/roadmap/test_effect.py tests/roadmap/test_version_compare.py`
- [x] 1.2 Implement `signal_link.py`, `effect.py`, `version_compare.py`, and `--since-version` support in `job_grade_report.py` and `commands/roadmap_eval_grades.py`
  - Verification: `$ uv run pytest tests/roadmap/test_signal_link.py tests/roadmap/test_effect.py tests/roadmap/test_version_compare.py tests/commands/test_roadmap_eval_grades.py tests/roadmap/test_job_grade_report.py`

## 2. Dashboards and Documents

- [x] 2.1 Add `Deploys` Argo CD annotation query for `devops` to `k8s/devops/dashboards/roadmap-pipeline.json` and update CLI reference and `docs/roadmap/job-success.md`
  - Verification: `$ uv run pytest tests/grafana/test_grafana_dashboards.py && uv run devops docs check`

Pending a person: render the `roadmap-pipeline` dashboard in Grafana after merge to verify `Deploys` annotations on Argo CD syncs.
Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
