# Tasks

## 1. Behavior

- [x] 1.1 Prove that both ConfigMaps load and that the sandbox file equals the base file without credentials
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py tests/commands/k8s/test_k8s_devops_stack.py -q`
- [x] 1.2 Set the task `alternatives` to `local/qwen3.8:27b` in both ConfigMaps
  - Verification: `$ uv run pytest tests/k8s/test_k8s_configmap.py -q`

## 2. Documents

- [x] 2.1 List `alternatives` as a local task in `docs/CLUSTER.md`
  - Verification: `$ uv run devops docs check`
