# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests in `tests/roadmap/test_live_allowlist.py` covering `check_live_marks`, `LIVE_ALLOWLIST`, `LIVE_EXTERNAL_ALLOWLIST`, and pytester out-of-tree exclusion
  - Kind: behavior.
  - Verification: `$ uv run pytest tests/roadmap/test_live_allowlist.py`
- [x] 1.2 Implement `tests/support/live_marks.py` and wire `check_live_marks`, `openspec_contract` marker handling, `pyproject.toml`, `Makefile`, `src/devops_cli/roadmap/runner_tools.py`, `tests/openspec/test_openspec_contract.py`, and `.github/workflows/ci.yml`
  - Kind: behavior.
  - Verification: `$ uv run pytest tests/roadmap/test_live_allowlist.py tests/invariants/test_hermetic_floor.py tests/config/test_isolation_tripwire.py tests/roadmap/test_roadmap_runner_tools.py && PATH="$PWD/node_modules/.bin:$PATH" make test-openspec`

## 2. Documents and ADR

- [x] 2.1 Write `docs/adr/0056-tests-double-edges-and-ratchet-programs.md`, mark `docs/adr/0007-tests-double-only-process-edges.md` superseded, migrate all `ADR 0007` citations in `src/`, `tests/`, `.github/`, and `docs/`, update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment, update `docs/TESTING.md`, and run `uv run devops docs generate`
  - Kind: other.
  - Verification: `$ uv run pytest tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py && uv run devops docs check`
