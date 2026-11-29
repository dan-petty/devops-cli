# Tasks

## 1. Tests First

- [x] 1.1 Add failing tests for `pages-health` step logic (`tests/roadmap/steps/test_roadmap_step_pages_health.py`) and CLI command (`tests/commands/test_roadmap_step_pages_health.py`) covering settings default, `off`/`plan`/`on`/`--dry-run` modes, legacy/workflow deploy history selection, failed & >24 h stale deploys with `devops-build-commit` and `Last-Modified` fallback, missing `lychee`, sitemap/home fallback & internal-only 404 groups, 404 `/pages` site skip, and no `PATCH /pages` writes
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_pages_health.py tests/commands/test_roadmap_step_pages_health.py`

## 2. Implementation

- [x] 2.1 Add `DEFAULT_ROADMAP_PAGES_HEALTH_MODE`, `RoadmapPagesHealthConfig` on `RoadmapConfig`, and `HELP.roadmap.step_pages_health*` strings
  - Verification: `$ uv run pytest tests/config/`
- [x] 2.2 Implement `src/devops_cli/roadmap/steps/pages_health.py` and `src/devops_cli/commands/roadmap_step_pages_health.py`, and register `pages-health` in `src/devops_cli/commands/roadmap_step.py`
  - Verification: `$ uv run pytest tests/roadmap/steps/test_roadmap_step_pages_health.py tests/commands/test_roadmap_step_pages_health.py tests/commands/test_roadmap_step.py`

## 3. Documents and Gates

- [x] 3.1 Regenerate CLI and settings documentation with `uv run devops docs generate` and run full local CI quality gates
  - Verification: `$ uv run devops docs generate && uv run devops ci --check --only docs,k8s,test-tree,openspec,lint,format,typecheck,constructs,startup-imports,uv-check,security`
