# Tasks

## 1. Add setting and agent env wiring

Kind: behavior.

- [x] 1.1 Write failing unit tests for `UV_INDEX_URL` propagation across repositories and URL validation in `tests/roadmap/phases/test_roadmap_phase_agent.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/phases/test_roadmap_phase_agent.py`
- [x] 1.2 Add `python_index_url` to `RoadmapImplementConfig`, wire `UV_INDEX_URL` in `src/devops_cli/roadmap/phases/agent.py`, and declare `DEVOPS_CLI_ROADMAP_IMPLEMENT_PYTHON_INDEX_URL` in `tests/security/test_config_declarations.py`
  - Verification: `$ uv run pytest -n 0 tests/roadmap/phases/test_roadmap_phase_agent.py tests/security/test_config_declarations.py`

## 2. Regenerate documentation

Kind: documents.

- [x] 2.1 Regenerate generated configuration and environment variable docs
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## Workflow follow-up

- Deploy the read-only pull-through Python package proxy (`dan-petty/homelab#1063`) and configure `roadmap.implement.python_index_url` to measure post-release `uv sync` median under 30 s.
