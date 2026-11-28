# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `_store_hint`, `_missing_hint`, and `multi_line=True` on the four private-key rows
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secrets.py`
- [x] 1.2 Add `multi_line` to `KeyringSource`, `KeyringSourceModel`, private-key rows, and `_store_hint`
  - Verification: `$ uv run devops ci test tests/k8s/test_cluster_secret_push.py tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secrets.py tests/k8s/test_cluster_secrets_file.py`

## 2. Documents

- [x] 2.1 Update `cluster-secrets-loader` OpenSpec requirements
  - Verification: `$ uv run devops openspec check`
