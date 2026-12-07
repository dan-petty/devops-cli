# Tasks

## 1. Behavior

- [x] 1.1 Write failing contract tests for non-leader signal, own-group refusal, start-time mismatch, seam liveness, and nested state lock deadlock
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/core/test_process_contract.py tests/k8s/test_k8s_port_forward_daemon.py`
- [x] 1.2 Add `filelock` dependency, move signal guards, race-closed pidfd stop, `process_start_ticks`, `process_is_running`, `tenacity` gh-token retry, and `spawn_detached` parameters into `core/process.py`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/core/test_process_contract.py tests/core/test_process.py tests/core/test_github_auth_token.py`
- [x] 1.3 Switch `state_file_lock` to `FileLock`, migrate `port_forward_daemon.py`, `tunnel.py`, `networking.py`, `service_probe.py`, `gateway_tune.py`, `template_sweep.py`, and `commands/devcontainer.py` onto the seam, and update fakes (`ProcessFake`, `EndedProcess`, `RunningForward`, `RecordingRunner`)
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/core tests/k8s tests/invariants/test_hermetic_floor.py tests/ai/test_ai_gateway_tune.py tests/ai/review/test_review_template_sweep.py tests/commands/test_devcontainer.py tests/commands/k8s/test_k8s_searxng_check.py -q`
- [x] 1.4 Migrate affected test suites (`test_k8s_port_forward_daemon.py`, `test_k8s_tunnel.py`, `test_ai_gateway_tune.py`, `test_review_template_sweep.py`, `test_devcontainer.py`, `test_k8s_searxng_check.py`) to `process_fake` and remove `isolate_proc_root` from `tests/conftest.py` and `tests/invariants/test_hermetic_floor.py`
  - Verification: `UV_COMPILE_BYTECODE=0 uv run pytest tests/invariants/test_hermetic_floor.py -q`

## 2. Rules and Documents

- [x] 2.1 Add ast-grep rule `process-seam-subprocess` and rule test, and update `process-killpg-guarded` and its rule test
  - Verification: `UV_COMPILE_BYTECODE=0 uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all && UV_COMPILE_BYTECODE=0 uv run --no-sync ast-grep test --skip-snapshot-tests`
- [x] 2.2 Update `ARCHITECTURE.md` and `docs/TESTING.md` to document leader-only group signaling and `process-seam-subprocess`
  - Verification: `make lint`
