# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/commands/k8s/test_k8s.py` verifying the `aquasecurity` Helm repo, `trivy-operator` release entry (with no `version` key), `--dry-run` resolution from an Application `targetRevision`, and unchanged Application/manifest/teardown tables
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s.py -k trivy_operator`
- [x] 1.2 Add the `aquasecurity` entry to `HELM_REPOS_BY_STACK["infra"]` and the `trivy-operator` entry to `HELM_RELEASES_BY_STACK["infra"]` in `src/devops_cli/commands/k8s/stack_lifecycle.py`
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s.py -k "trivy_operator or deploy_stack"`

## 2. Documents

- [x] 2.1 Add the `trivy-system` TCP 443 egress row (`mirror.gcr.io` and scanned image registries) to `SECURITY.md`
  - Verification: `$ uv run devops ci --check --only docs,k8s,test-tree,openspec,lint,format,typecheck,constructs,startup-imports,uv-check,security`
