# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/k8s/test_k8s_configmap.py` and `tests/infra/test_infra_drift_all.py` for rendering `infra.repos` into the ConfigMap and returning exit code 1 when no `infra.repos` entry has `plan` access or higher.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_configmap.py tests/infra/test_infra_drift_all.py`
- [x] 1.2 Pass `infra_repos` into `render_devops_configmap_content` in `src/devops_cli/k8s/configmap.py` and return exit code 1 for empty eligible repos in `src/devops_cli/infra/drift.py`.
  - Kind: behavior.
  - Verification: `$ uv run devops ci test tests/k8s/test_k8s_configmap.py tests/infra/test_infra_drift_all.py`

## 2. Documents

- [x] 2.1 Update the `infra-drift` capability spec delta and verify OpenSpec checks pass.
  - Kind: other.
  - Verification: `$ uv run devops openspec check`

Pending a person: after merge and `deploy-stack`, trigger `cronwf/infra-drift` in namespace `devops` to verify live drift checks; review the diff in tuicr (`tuicr -r origin/main..HEAD`).
