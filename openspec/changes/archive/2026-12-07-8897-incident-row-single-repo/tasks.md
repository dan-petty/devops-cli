# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing unit tests in `tests/roadmap/test_roadmap_incident.py` running the `incident` row in mode `on` across two `service.repos` entries with an active `CIJobTimeOverBudget` alert (verifying one issue in `repos[0]` and none in `repos[1]`, while per-repo triggers still run on `repos[1]`)
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py`
- [x] 1.2 Add `include_global_triggers` scoping in `src/devops_cli/roadmap/incident.py` and `_run_incident_adapter` in `src/devops_cli/roadmap/run.py`
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py`
- [x] 1.3 Configure `roadmap.incident.alertmanager_url` and `mode: "on"` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`, and add TCP 9093 monitoring egress to `k8s/devops/roadmap-service/networkpolicy-egress.yaml`
  - Verification: `$ uv run devops k8s lint k8s/devops && uv run pytest -n 4 tests/k8s/test_k8s_configmap.py`

## 2. Documents

Kind: other.

- [x] 2.1 Verify `openspec validate` and `uv run devops docs check` pass, and include active Alertmanager `GET /api/v2/alerts` summary in the pull request description
  - Verification: `$ uv run devops docs check`
