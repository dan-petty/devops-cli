# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests for `RoadmapIntakeConfig` defaults, `GatewayIntakeModel` call timeout, phase names on timeout/embed errors, 5xx retry & attempt limit, `TimeBudget` total deadline, failed-run `--timing-json`, and `p95 (n=20)` / `low sample (n=5)` timing reports
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/intake/test_roadmap_intake_timing.py tests/roadmap/intake/test_roadmap_intake_model_reply.py`
- [x] 1.2 Add `call_timeout_s`, `max_attempts`, `backoff_s`, and `total_timeout_s` defaults/settings, update `GatewayIntakeModel` (including `build_intake_model`), record `--timing-json` on failure in `_intake`, and add `p95` / `low sample` rendering in `timing.py`
  - Verification: `$ uv run pytest -n 0 -q tests/roadmap/intake/ tests/roadmap/test_roadmap_limit_classes.py tests/security/test_config_declarations.py tests/telemetry/test_roadmap_intake_implement_metrics.py`

## 2. Documents

- [x] 2.1 Update `docs/roadmap/intake-timing.md`, regenerate docs (`uv run devops docs generate`), archive change, and pass `uv run devops docs check && make lint`
  - Verification: `$ uv run devops docs check && make lint`
