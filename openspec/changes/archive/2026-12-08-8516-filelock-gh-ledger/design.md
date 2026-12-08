# Design

## Decisions
- **Singleton lock per ledger `.lock` file**: `FileLock(persist_path.with_suffix(".lock"), is_singleton=True)` allows safe same-thread re-entry (for example `acquire` -> `calculate_delay` -> `update_quota`), excludes competing threads and processes, and survives atomic ledger replacement via `tmp.replace(path)`.
- **Fail closed with `GitHubOperationError`**: Lock acquisition failures and `save_disk_quota` write failures raise `GitHubOperationError` with `operation` and `details={"path": ...}` instead of falling back to unlocked execution or logging and continuing.
- **Guard body isolation**: Only lock acquisition is wrapped in `except OSError`; inner callers' errors propagate unchanged.

## Rejected alternatives
- **Locking the ledger JSON inode directly**: Rejected because `save_disk_quota` replaces the inode atomically with `tmp.replace(path)`.
- **Keeping `fcntl.flock` with a warning fallback**: Rejected because unlocked fallback lets concurrent commands overwrite quota state and fails closed nowhere.
