# Design

## Decisions

1. **Use a fixed bubblewrap probe in `_sandbox_host_refusal()`**:
   Check `shutil.which("bwrap")` and `shutil.which(CONST_TOOL_PRLIMIT_BINARY)` first, then invoke `[bwrap, "--unshare-all", "--ro-bind", "/", "/", "--", "true"]` with `timeout=CONST_TOOL_SANDBOX_CHECK_TIMEOUT_SECONDS`. Never call `SandboxToolExecutor.host_refusal()` or `HostSandbox.build_bwrap_args`, keeping `SandboxToolExecutor` unchanged for its review callers.
2. **Propagate `subprocess.TimeoutExpired` from `_sandbox_host_refusal()` into `_execute_check_async()`**:
   Moving the `host_refusal` call inside `_execute_check_async`'s `try ... except subprocess.TimeoutExpired as exc:` block reuses the existing timeout handling (`passed=False`, `skipped=None`, `timed_out=True`, metric increment, and `(timed out after 30s)` message) without duplicating error-result construction.

## Rejected alternatives

- **Changing `SandboxToolExecutor.host_refusal()` for all callers**: Broadens contract changes to review scans unnecessarily when only the `bwrap` CI row must avoid circular reliance on `HostSandbox.build_bwrap_args`.
- **Returning a refusal string on timeout**: Treats a hung probe as `passed=True, skipped=...` and caches a skip pass on slow hosts.
