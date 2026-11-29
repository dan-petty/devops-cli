# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/commands/k8s/test_k8s.py` for rendering Helm chart sources with value files, failing on chart kube-linter findings, failing on an empty chart render, and running zero `helm template` calls for `k8s/devops`
  - Verification: `pytest tests/commands/k8s/test_k8s.py -k k8s_lint`
- [x] 1.2 Implement `write_application_renders` in `src/devops_cli/k8s/image_pins.py`, wire it into `k8s_lint` in `src/devops_cli/commands/k8s/security_audit.py`, and add `MESSAGES.k8s.kube_linter_empty_chart`
  - Verification: `pytest tests/commands/k8s/test_k8s.py tests/k8s/test_empty_environment_tree.py tests/k8s/test_app_render.py tests/k8s/test_image_pins.py`

## 2. Documents

- [x] 2.1 Update `k8s_lint` docstring and run `devops ci` doc/lint gates
  - Verification: `uv run --no-sync devops ci --only lint,format,typecheck,docs,openspec,constructs,test-tree,startup-imports`
