# Tasks

## 1. Behavior

- [x] 1.1 Write a failing test that runs the commands of the WorkflowTemplate
  - Verification: `$ uv run pytest -q tests/roadmap/refine/test_roadmap_refine_job_item.py -k workflow_template`
- [x] 1.2 Revert #11042 in the template, the command and the refine package
  - Verification: `$ uv run pytest -q tests/roadmap/refine tests/roadmap/test_roadmap_refine_pod.py tests/k8s/test_roadmap_refine_template.py`

## 2. Documents

- [x] 2.1 Correct the refine row of `docs/roadmap/jobs.md` and the command reference
  - Verification: `$ uv run devops docs check`
