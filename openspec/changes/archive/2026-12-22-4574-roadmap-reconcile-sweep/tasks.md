# Tasks

## 1. Behavior

- [x] 1.1 Add `sweep.py`, `devops roadmap sweep`, `devops roadmap metrics`, ACL rule, WorkflowTemplates, CronWorkflows, and NetworkPolicy
  - Verification: `$ uv run pytest tests/roadmap/test_roadmap_sweep.py tests/valkey/test_roadmap_state_acl_contract.py tests/k8s/test_cluster_secret_plan.py`
- [x] 1.2 Remove in-process `RepoWorker`, `_poll`, Lease rules, `service_lanes`/`service_jobs`/`service_job`, and update alerts and dashboard
  - Verification: `$ uv run pytest tests/prometheus/test_k8s_monitoring_alerting.py tests/invariants/test_no_removed_lane_names.py tests/invariants/test_dry_run_class_ratchet.py`
- [x] 1.3 Rotate `devops/valkey-roadmap-auth` ACL in the live cluster
  - Verification: `$ uv run devops k8s push-secrets --only devops/valkey-roadmap-auth --rotate`

## 2. Documents

- [x] 2.1 Update `docs/CLUSTER.md`, `k8s/README.md`, `docs/SERVICE_PATTERNS.md`, and regenerate CLI reference docs
  - Verification: `$ uv run devops docs check`
