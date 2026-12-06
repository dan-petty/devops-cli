# Tasks

## 1. Documents and ADRs

- [x] 1.1 Update `AW-G3` in `docs/guidelines/agentic-jobs.md`, add ADR `0057`, link `amended-by: ["0057"]` and `Status History` in ADR `0049`, regenerate `docs/adr/README.md`, and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` if needed.
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py`
- [x] 1.2 Validate `openspec validate --all --strict`, `uv run devops docs check`, and `make lint`.
  - Verification: `$ openspec validate --all --strict && uv run devops docs check && make lint`
