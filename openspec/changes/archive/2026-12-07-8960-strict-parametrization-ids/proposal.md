# Proposal: #8960

## Why
Four test modules assign identical parametrization IDs across repeated or distinct cases (`tests/commands/test_api_command_names.py`, `tests/core/test_subprocess_env_file_write.py`, `tests/commands/test_config_workspace_docs_dry_run.py`, and `tests/roadmap/stage/test_roadmap_stage_title.py`). Without `strict_parametrization_ids = true`, pytest silently numbers colliding IDs instead of failing collection.

## What Changes
- Remove the two duplicate `ai gateway model info` entries in `tests/commands/test_api_command_names.py`.
- Deduplicate `ALL_CASES` in `tests/core/test_subprocess_env_file_write.py` while keeping file order.
- Assign explicit unique parameter IDs in `tests/commands/test_config_workspace_docs_dry_run.py` and `tests/roadmap/stage/test_roadmap_stage_title.py`.
- Enable `strict_parametrization_ids = true` under `[tool.pytest.ini_options]` in `pyproject.toml`.
- Sets `skip_specs: true` because this test-suite and pytest-configuration change modifies no user-visible product behavior.

## Capabilities
None (`skip_specs: true`). Modifies only test files and pytest collection settings in `pyproject.toml`.

## Impact
Full-suite pytest collection fails immediately whenever a parametrized test introduces duplicate case IDs, preventing silent duplicate runs and ambiguous failure output.

## Feasibility
Confirmed by running `uv run pytest --collect-only -q -n 0 -o strict_parametrization_ids=true` on main, which failed collection in exactly those four test modules.

## Existing Tool Considered
Adopts built-in pytest 9 `strict_parametrization_ids` (repository pins `pytest==9.2.0`), requiring no custom test scanner or new dependency.
