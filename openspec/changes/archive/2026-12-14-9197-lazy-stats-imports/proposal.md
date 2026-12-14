# Proposal: #9197 — Load statsmodels, scipy, and pandas only when a fit runs

## Why

The MCP server and every `devops roadmap` command import `statsmodels`, `scipy`, and `pandas` at module import time even when no statistical fit runs, adding about 104 MiB of RSS and 1 s of startup latency to every process.

## What Changes

- Move module-level `statsmodels` and `scipy` imports into the functions that call them in `src/devops_cli/roadmap/effect.py`, `src/devops_cli/roadmap/version_compare.py`, `src/devops_cli/roadmap/outcome_fit.py`, and `src/devops_cli/review/precision.py`.
- Enable Ruff rule `TID253` in `pyproject.toml` with `banned-module-level-imports = ["statsmodels", "scipy", "pandas"]`.
- Add `tests/roadmap/test_imports.py` to assert in a clean subprocess that importing `devops_cli.ai.mcp.server` and `devops_cli.commands.roadmap` does not load `statsmodels`, `scipy`, or `pandas`.

## Capabilities

### New Capabilities

- `lazy-stats-imports`: enforces deferred loading of `statsmodels`, `scipy`, and `pandas` via Ruff `TID253` and a startup import regression test.
