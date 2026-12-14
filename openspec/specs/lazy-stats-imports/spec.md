# lazy-stats-imports Specification

## Purpose

Deferred loading keeps `statsmodels`, `scipy`, and `pandas` out of startup imports for the MCP server and CLI commands so memory and latency stay low until a statistical fit runs.

## Requirements

### Requirement: No eager startup import of statsmodels, scipy, or pandas
Importing `devops_cli.ai.mcp.server` or `devops_cli.commands.roadmap` SHALL NOT load `statsmodels`, `scipy`, or `pandas` into `sys.modules`, and Ruff `TID253` MUST forbid module-level imports of those three packages in `src/`.

#### Scenario: Subprocess startup import check
- **WHEN** `tests/roadmap/test_imports.py::test_mcp_server_and_roadmap_imports_without_statsmodels` imports `devops_cli.ai.mcp.server` and `devops_cli.commands.roadmap` in a clean Python subprocess
- **THEN** `{'statsmodels', 'scipy', 'pandas'} & set(sys.modules)` is empty

#### Scenario: Static lint check
- **WHEN** `uv run ruff check src` runs with `TID253` enabled in `pyproject.toml`
- **THEN** zero `TID253` violations are reported
