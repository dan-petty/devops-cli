# Design

## Decisions
- **Python preset (`PYTHON_PRESET`)**: Configure `static_check=(BIN_RUFF, "check", ".")`, `test_command=(BIN_PYTEST, "{tests}")`, `test_selection=True`, `docs_step=False`, `step_gates=None`, and `archive_argv=(BIN_OPENSPEC, "archive", "<change>", "--yes")`. Direct `ruff` and `pytest` resolve inside `.venv/bin`, which `checkout_environment` prepends on `PATH`.
- **Shell preset (`SHELL_PRESET`)**: Configure `static_check=(BIN_SHELLCHECK,)`, `test_command=None`, `test_selection=False`, `docs_step=False`, `step_gates=None`, and `archive_argv=(BIN_OPENSPEC, "archive", "<change>", "--yes")`.
- **Preset program invariant**: A single parametrized/looping test in `tests/roadmap/test_roadmap_toolchains.py` inspects `static_check`, `test_command`, `docs_verification`, `snapshot_update`, and `archive_argv` of every preset in `PRESETS`, strips a leading `uv run` if present, and asserts each program is in `RUNNER_TOOLS` and absent from `NOT_IN_RUNNER`.

## Rejected alternatives
- **Prefix commands with `uv run`**: Rejected because `RUNNER_TOOLS` checks would inspect only `uv` instead of directly verifying `ruff` and `pytest`.
- **Include `shfmt` in `shell`**: Rejected because `shfmt` is not in `RUNNER_TOOLS` and #4648 specifies `shellcheck`.
