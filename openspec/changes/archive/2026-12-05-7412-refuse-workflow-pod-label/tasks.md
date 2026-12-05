# Tasks

## 1. Behavior

- [x] 1.1 Write failing test in `tests/k8s/test_k8s_priority_classes.py` verifying `roadmap-service-jobs` refuses `workflows.argoproj.io/workflow`
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/k8s/test_k8s_priority_classes.py`
- [x] 1.2 Add the CEL rule to `k8s/devops/roadmap-service/admissionpolicy.yaml`
  - Verification: `$ unset VIRTUAL_ENV && uv run pytest -n 0 tests/k8s/test_k8s_priority_classes.py`

## 2. Documents and Static Checks

- [x] 2.1 Update `docs/CLUSTER.md`, validate manifests with `kubeconform` and `kube-linter`, run `ruff` and `devops docs check`, and archive OpenSpec change
  - Verification: `$ unset VIRTUAL_ENV && uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files && uv run devops docs check`
