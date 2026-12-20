# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for discovery, the Gitea check, the gate and the stack table
  - Verification: `$ uv run pytest tests/commands/k8s tests/k8s/test_gitea_doctor.py tests/k8s/test_k8s_argocd_gate.py`
- [x] 1.2 Implement the behavior
  - Verification: `$ uv run pytest tests/commands/k8s tests/k8s/test_gitea_doctor.py tests/k8s/test_k8s_argocd_gate.py`

## 2. Documents

- [x] 2.1 Update help text and generated documents
  - Verification: `$ uv run devops docs check`
