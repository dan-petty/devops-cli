# Tasks

## 1. Behavior

- [x] 1.1 Set `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` in `k8s/devops/cronjob-runner.yaml`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [x] 1.2 Derive `UV_INSECURE_HOST` in `environment()` for plain-HTTP index URLs and add unit test
  - Verification: `$ uv run pytest tests/roadmap/phases/test_roadmap_phase_agent.py -q`
- [x] 1.3 Add `k8s/devops/networkpolicy-runner-devpi.yaml` and register it in `k8s/devops/kustomization.yaml`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 2. Documents

- [x] 2.1 Post reference link on `#5542` after merge and verify rendered manifests
  - Verification: `$ kubectl kustomize k8s/devops > /dev/null`
