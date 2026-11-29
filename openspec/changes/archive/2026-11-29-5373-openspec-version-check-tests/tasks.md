# Tasks

## 1. Tests (TDD First)

- [x] 1.1 Update `test_the_gate_names_the_version_the_binary_prints`, `test_the_gate_reports_a_binary_that_prints_no_version`, and add nonzero-exit-with-stdout test in `tests/openspec/test_openspec_gate.py`
  - Verification: `$ uv run pytest tests/openspec/test_openspec_gate.py`

## 2. Implementation

- [x] 2.1 Check `returncode == 0` in `version_finding` inside `src/devops_cli/openspec/gate.py` so nonzero exits become `printed = None`
  - Verification: `$ uv run pytest tests/openspec/test_openspec_gate.py tests/core/test_openspec_command.py`

## 3. Mutation & Quality Gates

- [x] 3.1 Verify temporarily removing `returncode == 0` or `if printed is None:` causes `tests/openspec/test_openspec_gate.py` to fail, restore, run `devops ci` checks, and archive the OpenSpec change
  - Verification: `$ DEVOPS_CLI_CONFIG=config.example.yaml uv run devops openspec archive 5373-openspec-version-check-tests && DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,openspec`
