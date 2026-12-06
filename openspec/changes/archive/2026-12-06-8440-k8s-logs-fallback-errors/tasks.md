# Tasks

## 1. Fallback Error Handling and Filtering

- [x] 1.1 Write failing offline tests in `tests/ai/mcp/test_k8s_logql.py` and update `tests/k8s/test_loki_url_setting.py` to cover all 7 requirements (exit code 1 stderr, empty stdout + stderr, namespace-only refusal before kubectl, `--tail=-1` with `|=` and newest `limit` kept, `--tail=<limit>` without filter, CLI exit 1 printing stderr).
  - Verification: `$ uv run pytest -n 0 -q tests/ai/mcp/test_k8s_logql.py tests/k8s/test_loki_url_setting.py` fails on base
- [x] 1.2 Implement fallback fixes in `src/devops_cli/k8s/logql.py` (`_build_kubectl_logs_cmd`, `execute_kubectl_logql`).
  - Verification: `$ uv run pytest -n 0 -q tests/ai/mcp/test_k8s_logql.py tests/k8s/test_loki_url_setting.py tests/commands/k8s/test_k8s_logging_stack.py tests/commands/k8s/test_k8s_logs_loki_url.py` passes

## 2. Documents and Lint

- [x] 2.1 Validate OpenSpec, docs check, and full `make lint`.
  - Verification: `$ uv run devops openspec validate 8440-k8s-logs-fallback-errors && uv run devops docs check && make lint`
