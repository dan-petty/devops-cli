# Tasks

## 1. Behavior

- [x] 1.1 Add failing configmap test verifying every DeepSeek task sets `reasoning_effort`
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_configmap.py -k test_every_deepseek_task_sets_a_reasoning_effort`
- [x] 1.2 Set `reasoning_effort: medium` on all seven DeepSeek tasks in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml`
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_configmap.py`

## 2. Documents

- [x] 2.1 Verify no docs change is needed; both ConfigMaps carry the setting directly
  - Verification: `$ uv run devops docs check`
