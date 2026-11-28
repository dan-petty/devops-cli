# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for generated-by lines, `generated_from`, orphan deletion, `docs/index.md` marker sync via `sync_marker_block`, and `--format json` stdout output
  - Verification: `$ uv run devops ci test tests/docs/test_docs.py`
- [x] 1.2 Implement `generated_from`, generated-by line insertion, `sync_marker_block`, index completeness check, orphan deletion, and `--format json` stdout handling
  - Verification: `$ uv run devops ci test tests/docs/`

## 2. Documents and Verification

- [x] 2.1 Add `GENERATED_INDEX` markers to `docs/index.md` and run `uv run devops docs generate`
  - Verification: `$ uv run devops ci --check --only docs,openspec,lint,format,typecheck`
