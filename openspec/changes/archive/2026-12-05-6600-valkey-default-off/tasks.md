## 1. Template, Secret Table, and Tests
- [x] 1.1 Update `test_cluster_secret_plan.py` fail-first for `user default off`, 5 `sweep` prefixes, 9 `metrics` commands, no ACL commands, and `devops/devops-cli` role password adoption
- [x] 1.2 Update `DEVOPS_CACHE_VALKEY_ACL_TEMPLATE` and `CLUSTER_SECRETS` in `src/devops_cli/k8s/cluster_secrets.py`
- [x] 1.3 Update `k8s/README.md` and secret push/CLI test assertions

## 2. Manifests and Admission Policy
- [x] 2.1 Set `valkey.username: sweep` in `k8s/devops/configmap.yaml` and `configmap-sandbox.yaml`
- [x] 2.2 Update `k8s/devops/roadmap-service/admissionpolicy.yaml`, `deployment.yaml`, `cronjob*.yaml`, `mcp-server/deployment.yaml`, and `workflowtemplate-*.yaml`

## 3. Verification and Live Pre-Merge Push
- [x] 3.1 Run `ruff`, `mypy`, `ty`, `kubeconform`, `kube-linter`, `docs-check`, and targeted `pytest` suites
- [x] 3.2 Run `uv run devops openspec archive 6600-valkey-default-off`
- [x] 3.3 Run `uv run devops k8s push-secrets --only devops/devops-cli --plan` and push new role keys before merge
