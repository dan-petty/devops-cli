# Design: #9197 — Deferred loading of statsmodels, scipy, and pandas

## Context

- `generate_mcp_tools` imports every command module when `devops_cli.ai.mcp.server` loads, pulling `commands/roadmap.py` -> `roadmap/effect.py` and loading `statsmodels`, `scipy`, and `pandas` on every startup.
- `src/devops_cli/roadmap/job_grade.py` already defers `proportion_confint` inside its function body.

## Decisions

1. **Function-level imports in the four statistics modules.** Move the 8 top-level `statsmodels` and `scipy` imports inside the functions that invoke them so import cost is paid only when a fit or statistical test executes.
2. **Static guard with Ruff `TID253`.** Select `TID253` and set `banned-module-level-imports = ["statsmodels", "scipy", "pandas"]` in `pyproject.toml` so future top-level imports fail lint immediately.
3. **Runtime subprocess import guard.** Add `tests/roadmap/test_imports.py` (`test_mcp_server_and_roadmap_imports_without_statsmodels`) to catch transitive loads through third-party dependencies that static lint cannot inspect.
