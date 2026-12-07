# Tasks

## 1. The output (behavior)

- [x] 1.1 Write the failing tests in `tests/commands/test_grafana.py`: no `--output` and `--output -` print JSON and write no file.
  - Verification: `$ uv run pytest tests/commands/test_grafana.py -q`
- [x] 1.2 Print on stdout when `--output` is absent or `-`, give `--output` its help text, and run `uv run devops docs generate`.
  - Verification: `$ uv run pytest tests/commands/test_grafana.py tests/commands/test_api_command_names.py -q && uv run devops docs check`

## 2. The artifacts (documents)

- [x] 2.1 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 8942-grafana-dashboards-get-prints-json --strict`
