# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for indexing `SECURITY.md#agent-steps`, `AGENTS.md#rules-for-every-task`, and repo-root fallback
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_resolve.py -k owner_decision`
- [x] 1.2 Replace ADR 0038 reader in `src/devops_cli/roadmap/resolve.py` and verify zero `0038` references
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/test_roadmap_resolve.py tests/roadmap/stores/test_job_comment_writer.py`

## 2. Documents

- [x] 2.1 Update `openspec/specs/roadmap-resolve/spec.md` and validate OpenSpec
  - Verification: `$ uv run devops openspec validate --all --strict`
