# Tasks

## 1. Configuration

- [x] 1.1 Exclude `^docs/adr/\d{4}-` on the `rumdl-check` hook in `.pre-commit-config.yaml`
  - Verification: `$ uv run pre-commit run rumdl-check --files docs/adr/0010-openspec-is-the-spec-and-change-proposal-layer.md && uv run pre-commit run rumdl-check --files docs/adr/README.md`

## 2. Verification

- [x] 2.1 Verify ADR invariants, docs, pre-commit hooks, OpenSpec, and CI gates
  - Verification: `$ uv run pytest tests/invariants/test_adr_records.py && uv run devops docs check && uv run devops openspec check && uv run devops ci --check --only lint,format,typecheck,security,docs,openspec,test-tree`
