# Tasks

## 1. Behavior

- [x] 1.1 Update tests in `tests/commands/k8s/test_k8s_gpu_placement.py` to assert `llm/profiles/ollama-profiles.yaml` and forbid `kubectl label node` across `gpu_node_*` warnings
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s_gpu_placement.py`
- [x] 1.2 Update `gpu_node_without_total` and `gpu_node_total_not_accepted` in `src/devops_cli/lang/en/messages.py`
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s_gpu_placement.py`

## 2. Documents

- [x] 2.1 Archive OpenSpec change and verify docs and CI gates
  - Verification: `$ uv run devops openspec check && uv run devops docs check`
