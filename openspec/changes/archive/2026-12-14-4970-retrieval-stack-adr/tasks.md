# Tasks

## 1. Behavior

- [x] 1.1 Add `docs/adr/0073-retrieval-stack.md` with MADR 4 front matter, retrieval stack, trial results, rejected options, and `Leaving the Tool`
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py`
- [x] 1.2 Set `status: accepted` and `body-hash`, regenerate `docs/adr/README.md`, and update the ADR budget comment in `src/devops_cli/config/constants.py`
  - Verification: `$ uv run devops docs generate && uv run devops docs check && uv run pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py`
