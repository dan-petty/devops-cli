# Tasks

## 1. Tests and Gate Checks
- [x] 1.1 Write failing tests for `devops k8s mcp-server-check` (data pass, settings error, forbidden verb/resource, delete pods RBAC failure, dry-run, cluster secrets & stack manifests) and add k8s gate check assertions for `mcp-server` RBAC & egress
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s_mcp_server_check.py`

## 2. Implementation
- [x] 2.1 Add `mcp-server` ServiceAccount, read-only ClusterRole/ClusterRoleBinding, egress NetworkPolicy, Secret entries, Deployment env/SA wiring, and `configmap.example.yaml` defaults
- [x] 2.2 Implement `devops_cli.k8s.mcp_server_check` and `devops k8s mcp-server-check` command with help text and defaults
  - Verification: `$ uv run pytest tests/commands/k8s/test_k8s_mcp_server_check.py tests/k8s/test_cluster_secret_key_refs.py tests/k8s/test_cluster_secret_plan.py tests/k8s/test_cluster_secret_push.py tests/commands/k8s/test_k8s_devops_stack.py`

## 3. Documents and Gates
- [x] 3.1 Regenerate docs and pass `openspec check`, `diff-cover`, and CI quality gates
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,constructs,k8s,test-tree`
