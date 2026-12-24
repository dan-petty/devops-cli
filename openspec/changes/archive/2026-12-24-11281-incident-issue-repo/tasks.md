# Tasks

## 1. Behavior

- [x] 1.1 Write the failing tests of the step
  - Verification: `$ uv run pytest tests/commands/test_roadmap_step_incident_issue_repo.py`
- [x] 1.2 Add the setting, the check, the search of the first repository and the close in the two repositories
  - Verification: `$ uv run pytest tests/commands/test_roadmap_step_incident_issue_repo.py tests/commands/test_roadmap_step_incident.py tests/roadmap/test_roadmap_incident.py tests/roadmap/test_roadmap_incident_close_quiet.py`

## 2. Documents

- [x] 2.1 Describe the setting in `docs/CLUSTER.md` and `k8s/README.md`, and generate the reference documents
  - Verification: `$ uv run devops docs generate --check`
