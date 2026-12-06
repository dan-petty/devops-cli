# Tasks

## 1. Tests and red baseline

- [x] 1.1 Replace `test_uv_flag_injection_contract` with `test_uv_flag_contract` and move `test_subprocess_telemetry_masks_secrets_in_error_sample` into `tests/core/test_process_contract.py`
  - Verification: `uv run pytest -n 0 -q tests/core/test_process_contract.py -k "test_uv_flag_contract or test_subprocess_telemetry_masks_secrets_in_error_sample"`
- [x] 1.2 Remove async process runner and preview injection tests and obsolete helpers
  - Verification: `uv run --no-sync pytest -n 0 tests/core tests/commands/test_uv.py tests/commands/test_test_runner.py tests/roadmap/test_roadmap_runner_tools.py tests/roadmap/test_live_allowlist.py -q`

## 2. Production code, config, and docs

- [x] 2.1 Remove `run_async`, `run_subprocess_async`, async stop helpers, and `prepare_tool_cmd` / `prepare_cmd` glue, and add `"audit-command"` to `pyproject.toml` `[tool.uv] preview-features`
  - Verification: `env UV_MALWARE_CHECK=0 uv audit && env UV_MALWARE_CHECK=0 uv check`
- [x] 2.2 Update `ARCHITECTURE.md`, `docs/TESTING.md`, and OpenSpec deltas (`subprocess-environment`, `subprocess-spans`, `command-dry-run-class`)
  - Verification: `make lint`
