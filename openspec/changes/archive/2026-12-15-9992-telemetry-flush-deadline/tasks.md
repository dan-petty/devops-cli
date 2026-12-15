## 1. Implementation

- [x] 1.1 Enforce one shared monotonic deadline across `_flush_lock` acquisition, library spans, tracer and logger `force_flush`, and `wait_futures` in `src/devops_cli/telemetry/tracer.py`.
- [x] 1.2 Bound SDK `force_flush` calls via daemon thread join so an SDK that ignores `timeout_millis` cannot overrun the flush deadline.

## 2. Verification

- [x] 2.1 Add deadline enforcement tests in `tests/telemetry/test_flush_deadline.py`.
- [x] 2.2 Run telemetry unit tests, `mypy`, `ruff`, `bandit`, `devops docs check`, and `devops test fail-to-pass --base origin/main`.
