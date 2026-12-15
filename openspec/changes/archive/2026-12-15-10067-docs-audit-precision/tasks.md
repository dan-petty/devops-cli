# Tasks

## 1. Behavior

- [x] 1.1 Filter false-positive path claims in `docs_audit_claims.py` (#10067)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`
- [x] 1.2 Honor frozen-ADR, archive, and config `rumdl` exclusions in `.rumdl.toml` and `docs_audit.py` (#10068)
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -n 4 tests/roadmap/steps/test_roadmap_step_docs_audit.py`

## 2. Documents

- [x] 2.1 Verify generated documentation and OpenSpec specs
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops docs check`
