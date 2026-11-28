# Tasks

## 1. Behavior

- [x] 1.1 Write failing TDD tests in `tests/invariants/test_rumdl_links.py` for the `docs` row `also_cmds` wiring, 4-class scope selection, and `RUNNER_TOOLS` declaration
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_rumdl_links.py`
- [x] 1.2 Pin `rumdl==0.3.8`, add `.rumdl.toml`, add `rvben/rumdl-pre-commit` hook (`v0.3.8`), add Renovate group, implement `tests/gate/rumdl_links.py`, wire `rumdl_links` into `docs` row and `CONST_GATE_MODULE_ROWS`, and declare `rumdl` in `RUNNER_TOOLS`
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_rumdl_links.py && uv run python -c "from tests.gate.rumdl_links import check_rumdl_reports_each_defect; check_rumdl_reports_each_defect()"`

## 2. Other

- [x] 2.1 Remove `_broken_links`, `_heading_ids`, and its three link tests from `tests/invariants/test_agents_md.py` while keeping routing assertions
- [x] 2.2 Update `CONTRIBUTING.md`, `docs/TESTING.md`, and `docs/SDLC.md` to document `rumdl check` and `test_rumdl_links.py`
- [x] 2.3 Run full validation (`devops openspec check`, `devops ci --check --only docs,openspec,lint,format,test-tree,domain,constructs`, pre-commit hook check, and invariant tests)
  - Verification: `$ uv run devops ci --check --only docs,openspec,lint,format && uv run pytest -n 0 tests/invariants/test_rumdl_links.py tests/invariants/test_agents_md.py tests/roadmap/test_roadmap_runner_tools.py`
