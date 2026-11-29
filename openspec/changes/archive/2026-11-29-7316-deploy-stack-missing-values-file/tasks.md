# Tasks

## 1. Behavior

- [x] 1.1 Add failing unit and CLI tests in `tests/k8s/test_environment.py` and `tests/commands/k8s/test_k8s.py` for missing in-tree values files in `deploy-stack` and `teardown-stack`
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main`
- [x] 1.2 Implement `SourceTrees.origin_value_file`, `EnvironmentTree.require_value_files`, and call it from `deploy_stack` and `teardown_stack`
  - Verification: `$ uv run pytest tests/k8s/test_environment.py tests/commands/k8s/ -q`

## 2. Documents

- [x] 2.1 Add `k8s-helm-deploy` requirements and validate OpenSpec and CI checks
  - Verification: `$ uv run devops openspec check`
