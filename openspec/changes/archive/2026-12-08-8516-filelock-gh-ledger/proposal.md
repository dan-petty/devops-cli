# Proposal: #8516

## Why
`github/rate_limiter.py` uses a hand-written advisory lock (`DISK_LOCK_STATE`, `fcntl.flock`, and an unlocked warning fallback) while `record_throttle` writes the quota ledger without taking a disk lock or reading disk state first, allowing stale limiters to overwrite concurrent counts. Three more modules (`sandbox/registry.py`, `ai/review/adjudication.py`, and `security/mypy.py`) also carry duplicate `fcntl.flock` wrappers, and `save_disk_quota` logs and swallows write errors.

## What Changes
- Replace `DISK_LOCK_STATE`, `_acquire_advisory_lock`, `_release_advisory_lock`, `disk_quota_lock`, and `import fcntl` in `github/rate_limiter.py` with `filelock.FileLock(persist_path.with_suffix(".lock"), is_singleton=True)` (or `nullcontext()` when `persist_path` is `None`).
- Sync and update `record_throttle` under `_lock` and `_ledger_lock`, fail closed on lock/save `OSError` by raising `GitHubOperationError` with the failing path in `details`, and document the fork inheritance limit in `GitHubRateLimiter`.
- Replace `fcntl.flock` wrappers in `sandbox/registry.py`, `ai/review/adjudication.py`, and `security/mypy.py` with `FileLock`.

## Capabilities
- `github-rate-limiter`: Thread-safe and process-safe singleton `FileLock` guarding GitHub quota ledger reads, updates, and writes, failing closed with `GitHubOperationError`.

## Impact
- Removes all custom `fcntl` lock wrappers across the four modules and prevents stale limiters from overwriting concurrent quota updates or sending requests without the lock.

## Feasibility
Confirmed against `src/devops_cli/github/rate_limiter.py`, `src/devops_cli/sandbox/registry.py`, `src/devops_cli/ai/review/adjudication.py`, `src/devops_cli/security/mypy.py`, and `pyproject.toml:98` (`filelock==4.3.3`).

## Existing Tool Considered
Reuses `filelock==4.3.3` (`FileLock`) already pinned in `pyproject.toml:98` and used by `src/devops_cli/k8s/port_forward_daemon.py`.
