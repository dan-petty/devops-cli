# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `#4714` trigger settings, SLO math, low-sample rule, burn-rate / budget / alert / revert incident triggers, 7-day stage SLI, T10 timeline ordering, and PromQL query attribution
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/project_review/test_review_sre.py tests/config/test_project_review_namespaces_setting.py`
- [x] 1.2 Add `roadmap.project_review.incident_triggers` settings and defaults, `ReviewData.sre` Pydantic models, `src/devops_cli/roadmap/project_review/sre.py`, and `run_review` / `render_review` wiring
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run pytest -q tests/roadmap/project_review/test_review_sre.py tests/config/test_project_review_namespaces_setting.py`

## 2. Documents

- [x] 2.1 Regenerate and verify `docs/CONFIGURATION.md` and `docs/ENV_VARS.md`
  - Verification: `$ UV_COMPILE_BYTECODE=0 uv run devops ci docs`
