# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/docs/test_docs_inventory.py` verifying parity, single regex compilation and match per class, no `PurePosixPath.full_match` in `hand_written_documents`, and class ordering
  - Verification: `$ uv run devops ci test tests/docs/test_docs_inventory.py`
- [x] 1.2 Implement compiled per-class inventory pattern caching in `src/devops_cli/docs/inventory.py`
  - Verification: `$ uv run devops ci test tests/docs/`

## 2. Verification and Benchmark

- [x] 2.1 Measure before/after timing of `check_documented_argv` and `test_docs_cli_generate_and_check` and run static checks
  - Verification: `$ uv run devops ci --check --only docs,openspec,lint,format,typecheck,test-tree`
