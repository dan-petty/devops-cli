# Tasks

## 1. The option (behavior)

- [x] 1.1 Write the failing test in `tests/telemetry/test_usage_error_report.py`: with `loki.url` empty the command refuses a Loki source, and exits 0 with `--loki-url`.
  - Verification: `$ uv run pytest tests/telemetry/test_usage_error_report.py -q`
- [x] 1.2 Add `--loki-url` and its help text, pass it to the plan and the report, and run `uv run devops docs generate`.
  - Verification: `$ uv run pytest tests/telemetry -q && uv run devops docs check`

## 2. The artifacts (documents)

- [x] 2.1 Validate the change artifacts.
  - Verification: `$ uv run devops openspec validate 8943-add-the-loki-url-option-to-usage-errors --strict`
