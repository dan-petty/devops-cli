# Tasks

## 1. Bucket-root index generation

Kind: behavior. Reads: `src/devops_cli/store/kinds.py`, `src/devops_cli/store/indexes.py`, `src/devops_cli/store/ops.py`, `src/devops_cli/store/store_plans.py`, `src/devops_cli/store/__init__.py`. Changes: the same files and `tests/store/test_store_kinds_and_queue.py`, `tests/commands/test_store.py`.

- [x] 1.1 Add failing tests for `bucket_index_keys()`, `kinds_for_bucket()`, `rebuild_bucket_index()`, nested prefixes, empty buckets, and `devops store publish` bucket-root index output.
  - Verification: `$ uv run pytest -n 0 tests/store/test_store_kinds_and_queue.py tests/commands/test_store.py -q`
- [x] 1.2 Implement bucket-root index generation in `kinds.py`, `indexes.py`, `ops.py`, `store_plans.py`, and `__init__.py`.
  - Verification: `$ uv run pytest -n 0 tests/store/ tests/commands/test_store.py tests/roadmap/project_review/test_review_publish.py -q`

## 2. Quality checks

Kind: verification.

- [x] 2.1 Run ruff, mypy, and docs checks on the store module and tests.
  - Verification: `$ uv run ruff check src/devops_cli/store/ tests/store/ tests/commands/test_store.py && uv run mypy src/devops_cli/store/ && uv run devops docs check`
