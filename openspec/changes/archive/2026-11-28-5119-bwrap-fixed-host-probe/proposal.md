# Proposal: #5119

## Why

The `bwrap` row of `devops ci` (`_sandbox_host_refusal` in `src/devops_cli/commands/ci.py`) currently checks host bubblewrap support via `SandboxToolExecutor().host_refusal()`. That method calls `_host_cause()`, which builds its probe arguments with `HostSandbox.build_bwrap_args` — the very product code that the `bwrap` row tests. If a regression breaks `HostSandbox.build_bwrap_args`, `_sandbox_host_refusal()` returns a refusal string and `_execute_check_async` treats it as a skipped pass (`passed=True, skipped=<cause>`). In addition, a probe timeout returns a refusal string rather than failing the row.

## What Changes

- Update `_sandbox_host_refusal()` in `src/devops_cli/commands/ci.py` to:
  - Check that `bwrap` and `prlimit` (`CONST_TOOL_PRLIMIT_BINARY`) exist on `PATH` using `shutil.which`.
  - Probe host sandbox support with the fixed command `[bwrap, "--unshare-all", "--ro-bind", "/", "/", "--", "true"]` (without calling `SandboxToolExecutor.host_refusal()` or `HostSandbox.build_bwrap_args`).
  - Let `subprocess.TimeoutExpired` propagate when the probe times out.
- Update `_execute_check_async()` in `src/devops_cli/commands/ci.py` so `host_refusal()` runs inside the `subprocess.TimeoutExpired` handler and returns `CheckResult(passed=False, skipped=None, timed_out=True, ...)`.
- Extend `tests/commands/test_ci_bwrap_row.py` with tests covering:
  - Fixed probe independence from broken `HostSandbox.build_bwrap_args`.
  - Fixed probe running the `bwrap` suite and failing cleanly when the suite fails.
  - Missing `prlimit` / `bwrap` or failed fixed probe skipping with refusal cause.
  - Probe timeout failing the `bwrap` row (`passed is False`, `skipped is None`, `timed_out is True`, exit code 1).
- Update `openspec/specs/ci-gate-rows/spec.md` for the `bwrap` row fixed probe and timeout failure behavior.

## Capabilities

- `ci-gate-rows`: Decouple the `bwrap` host check from `HostSandbox.build_bwrap_args` and fail closed on probe timeout.

## Impact

- Any regression in `HostSandbox.build_bwrap_args` is caught by the `bwrap` test suite rather than masked as a host skip.
- A hung host bubblewrap probe fails the `bwrap` row with timeout details instead of passing as skipped.

## Feasibility

Verified in `src/devops_cli/commands/ci.py` (`_execute_check_async` at lines 581-686, `_sandbox_host_refusal` at lines 855-860), `src/devops_cli/security/tool_executor.py` (`_host_cause` at lines 754-786), `tests/commands/test_ci_bwrap_row.py`, and `openspec/specs/ci-gate-rows/spec.md`.

## Existing Tool Considered

No open library decides host bubblewrap support independently of the product sandbox command; the fix updates `_sandbox_host_refusal` and `_execute_check_async` directly (~15 lines of product code plus tests).
