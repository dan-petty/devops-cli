# Tasks

## 1. Behavior

- [x] 1.1 Write failing guard test `test_a_console_does_not_read_force_color_from_the_shell` in `tests/output/test_output.py` and confirm it fails under `FORCE_COLOR=1 GITHUB_ACTIONS=true`.
  - Verification: `$ FORCE_COLOR=1 GITHUB_ACTIONS=true uv run pytest -n 0 tests/output/test_output.py::test_a_console_does_not_read_force_color_from_the_shell -q`
- [x] 1.2 Add `pytest-env==1.9.0` to `dev` in `pyproject.toml`, update `uv.lock`, and set `env = ["U:FORCE_COLOR"]` in `[tool.pytest.ini_options]`.
  - Verification: `$ FORCE_COLOR=1 GITHUB_ACTIONS=true uv run pytest tests/output tests/commands -n4 -q`

## 2. Documents

- [x] 2.1 Update `console-output` OpenSpec requirements and run strict lint and OpenSpec validation.
  - Verification: `$ make lint && uv run devops openspec validate --all --strict`
