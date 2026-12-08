# Tasks

## 1. Behavior

- [x] 1.1 Create ADR 0061 with computed `body-hash`, supersede ADRs 0018, 0030, and 0036 without modifying their bodies, and update `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` comment counts
  - Verification: `$ UV_COMPILE_BYTECODE=0 .venv/bin/pytest -n 0 tests/invariants/test_adr_records.py tests/roadmap/test_roadmap_adr.py -q`
- [x] 1.2 Remove unused `roadmap.run_output`, retire `roadmap-run-output`, and migrate citations across `src/`, `tests/`, `k8s/`, `SECURITY.md`, and `openspec/specs/`
  - Verification: `$ UV_COMPILE_BYTECODE=0 .venv/bin/pytest tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_alternatives_project_facts.py tests/roadmap/test_roadmap_run_job.py tests/github/test_github_app_identity.py -q`

## 2. Documents

- [x] 2.1 Regenerate docs (`devops docs generate`), update `docs/` citations, and run `make lint`
  - Verification: `$ UV_COMPILE_BYTECODE=0 make lint`
