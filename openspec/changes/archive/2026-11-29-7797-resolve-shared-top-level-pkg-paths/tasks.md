# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/docs/test_docs_path_collector.py` for shared top-level `github/` and `src/devops_cli/github/` resolution in `check_documented_paths` and `DocGenerator.check_docs`
  - Verification: `$ uv run devops ci test tests/docs/test_docs_path_collector.py`
- [x] 1.2 Update `_missing_concrete_path` and `_missing_placeholder_path` in `src/devops_cli/docs/path_collector.py` to check `src/devops_cli/` after an unmatched top-level check
  - Verification: `$ uv run devops ci test tests/docs/test_docs_path_collector.py tests/docs/test_docs.py tests/docs/test_docs_source_argv_collector.py`

## 2. Checks

Kind: other.

- [x] 2.1 Verify OpenSpec, linting, formatting, types, docs, and CI checks pass
  - Verification: `$ uv run devops openspec check && uv run devops ci --check --only lint,format,typecheck,constructs,swallowed-failures,deps,docs`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
