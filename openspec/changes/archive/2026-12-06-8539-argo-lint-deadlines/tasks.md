# Tasks

## 1. Hook, Policy, and Registration

- [x] 1.1 Add `argo-lint` hook in `.pre-commit-config.yaml` and register `hook:argo-lint` on `sh` in `src/devops_cli/roadmap/runner_tools.py`
  - Verification: `uv run pre-commit run argo-lint --hook-stage manual --all-files`
- [x] 1.2 Add `k8s/devops/admissionpolicy-workflowtemplate.yaml` (`workflowtemplate-required-fields` policy and binding), list in `k8s/devops/kustomization.yaml`, and register in `PRODUCT_MANIFESTS_BY_STACK["devops"]`
  - Verification: `uv run devops k8s deploy-stack --stack devops --dry-run`

## 2. Documentation and Verification

- [x] 2.1 Update `k8s/README.md` (naming `argo-lint` and `workflowtemplate-required-fields`) and `docs/adr/0052-argo-workflows-is-the-engine-of-the-roadmap-jobs.md` `Status History`
  - Verification: `rg -n 'argo-lint|admission policy' k8s/README.md docs/adr/0052-*.md && ! rg -n 'devops ci' k8s/README.md`
- [x] 2.2 Run `make lint` (`argo-lint`, `kube-linter`, `kubeconform`, `openspec-validate`) and k8s/ADR/runner-tool tests
  - Verification: `make lint && uv run pytest -n 0 -q tests/commands/k8s/test_k8s_devops_stack.py tests/roadmap/test_roadmap_runner_tools.py tests/invariants/test_adr_records.py`
