# Tasks

## 1. Behavior

- [x] 1.1 Deduplicate parametrized cases and add unique IDs across the 4 colliding test modules.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/commands/test_api_command_names.py tests/core/test_subprocess_env_file_write.py tests/commands/test_config_workspace_docs_dry_run.py tests/roadmap/stage/test_roadmap_stage_title.py -q`
- [x] 1.2 Enable `strict_parametrization_ids = true` in `pyproject.toml` and verify full-suite collection passes with 0 duplicate IDs.
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest --collect-only -q -n 0`

## 2. Documents

- [x] 2.1 Validate OpenSpec metadata and repository checks (`make lint`).
  - Verification: `UV_COMPILE_BYTECODE=0 make lint`
