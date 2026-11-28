# Tasks

## 1. Behavior

- [x] 1.1 Update/add failing tests for created-Secret restarts in push, `--plan`, and `--dry-run`
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py`
- [x] 1.2 Update `_needs_restart` and `_plan_writes` in `src/devops_cli/k8s/secret_push.py`
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py`

## 2. Documents

- [x] 2.1 Update CLI help, regenerate `docs/commands/k8s.md`, and update `k8s/README.md` and `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs generate --check && uv run devops ci docs`
