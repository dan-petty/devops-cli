# Tasks

## 1. Behavior

- [x] 1.1 Write failing tests for `passthrough_candidate`, `hinted` precedence, `NEVER_WRAPPED` exclusion at call time, `unknown_option` separation, and `is_proposal` thresholds.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/telemetry/test_usage_error_report.py -q`
- [x] 1.2 Implement `PASSTHROUGH_CANDIDATE`, call-time `REGISTRY` / `NEVER_WRAPPED` lookup, and `_classify_group` rules in `src/devops_cli/telemetry/usage_error_report.py`.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run pytest --no-cov tests/telemetry/test_usage_error_report.py -q`

## 2. Documents

- [x] 2.1 Validate OpenSpec delta, docs, and static gates.
  - Verification: `$ env DEVOPS_CLI_CONFIG=config.example.yaml uv run devops ci --only lint,format,typecheck,docs`
