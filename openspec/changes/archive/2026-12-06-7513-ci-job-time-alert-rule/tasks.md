# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_roadmap_incident.py` for first `CIJobTimeOverBudget` filing, repeat comment deduplication, critical severity non-duplication, silence suppression, and `ALLOWED_ALERT_LABELS` filtering
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_incident.py`
- [x] 1.2 Implement `CIJobTimeOverBudget` trigger handling and `ALLOWED_ALERT_LABELS` additions in `src/devops_cli/roadmap/incident.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_incident.py`

## 2. Verification

- [x] 2.1 Verify static checks and docs check
  - Verification: `$ uv run devops docs check && make lint`

## Workflow follow-up

- Homelab collector (`githubreceiver`), PromQL alert rule, and Alertmanager route are deferred to `#8722`.

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
