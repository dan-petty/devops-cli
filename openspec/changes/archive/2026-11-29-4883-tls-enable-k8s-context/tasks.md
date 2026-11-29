# Tasks

## 1. Behavior

- [x] 1.1 Add failing context-validation and kubectl-forwarding tests for `enable-k8s` in `tests/commands/test_tls_cmd.py`
  - Verification: `$ uv run pytest tests/commands/test_tls_cmd.py -k enable_k8s`
- [x] 1.2 Replace `validate_k8s_name(context, "context")` with `validate_k8s_context_name(context)` in `src/devops_cli/commands/tls.py`
  - Verification: `$ uv run pytest tests/commands/test_tls_cmd.py`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change and verify CI gates pass
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree,constructs`
