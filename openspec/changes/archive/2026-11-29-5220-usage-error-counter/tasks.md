# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests in `tests/telemetry/test_usage_errors.py` asserting pre-flush export of `devops_cli_usage_error_total` (`otlp.received(OtlpSignal.METRICS)`) on root unknown command / option errors and continued recording afterwards
  - Verification: `$ uv run pytest tests/telemetry/test_usage_errors.py -q`
- [x] 1.2 Flush active tracer metrics in `record_usage_error()` (`src/devops_cli/telemetry/usage_errors.py`) using `flush_tracer()` (calling `MeterProvider.force_flush()` before `get_metrics_data()` in `src/devops_cli/telemetry/tracer.py` if present) and update `record_usage_error`'s docstring
  - Verification: `$ uv run pytest tests/telemetry/test_usage_errors.py tests/telemetry/test_telemetry.py -q`

## 2. Documents

- [x] 2.1 Update `src/devops_cli/docs/generator.py` and regenerate `docs/TELEMETRY.md` via `uv run devops docs generate` to describe usage-error metric flushing before exit code 2
  - Verification: `$ uv run devops ci --check --only docs,openspec,lint,format,typecheck`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
