# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `--field-selector=status.phase=Running`, `_first_running_pod`, and unfiltered `.items[0]` source scan
  - Verification: `$ uv run devops ci test tests/commands/test_k8s_bootstrap_mattermost.py`
- [x] 1.2 Add `--field-selector=status.phase=Running` and `_first_running_pod` in `manifest_plans.py`, `mattermost_bootstrap.py`, and `stack_lifecycle.py`
  - Verification: `$ uv run devops ci test tests/commands/test_k8s_bootstrap_mattermost.py tests/commands/k8s/test_k8s.py`

## 2. Documents

- [x] 2.1 Update `mattermost-bootstrap` OpenSpec requirements for Running pod filtering
  - Verification: `$ uv run devops openspec check`
