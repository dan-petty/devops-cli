# Tasks

## 1. Measurement and removal

- [x] 1.1 Measure live `valkey-runs` key and client counts in namespace `llm`
  - Verification: `kubectl -n llm exec <valkey-runs pod> -- valkey-cli DBSIZE` (`0`) and `CLIENT LIST` (`1`)
- [x] 1.2 Remove `RunIndex`, `RunIndexNotConfiguredError`, `share_runs`, `reindex`, `valkey-runs-auth`, `llm/valkey-runs.yaml`, and `runs.index_*` settings; make `devops ai runs connect` exit 1 naming the local run store
  - Verification: `uv run pytest tests/ai/test_run_store.py tests/ai/test_run_comparison.py`

## 2. Documents and checks

- [x] 2.1 Regenerate docs and update affected tests and living specs
  - Verification: `uv run devops docs generate && uv run devops docs check`
