# Design

## Decisions
- Use `ensure_data_gitignore(data_root: Path) -> Path` backed by `@functools.cache` on the resolved root so each process attempts creation once per data root and resets cleanly in `reset_repo_caches()`.
- Create the directory if missing and write `.gitignore` with `open("x")` so concurrent processes race safely and existing `.gitignore` files remain untouched. Log a warning on other `OSError` failures and return the path.
- Restrict automatic creation in `resolve_data_path` to relative `settings.data.dir` paths outside `reads_untrusted_trees()`, skipping absolute `data.dir` / `DEVOPS_CLI_DATA_DIR` and `~/.local/share/devops-cli`.
- Explicitly invoke `ensure_data_gitignore(clone.path / ".data")` in `implement_phases.py` and `fix_checks_phases.py` before creating `CONST_ROADMAP_IMPLEMENT_SCRATCH_DIR`.
- Defer `OsvScanner.snapshot_digest` computation from `__init__` to first property access so `global_scanner_registry` initialization does not eagerly resolve `.data/cache` at module import time.

## Rejected alternatives
- Adding `.data/` to each target repository's `.gitignore` (requires per-repo edits and does not update existing repos via template).
- Writing `.git/info/exclude` (modifies hidden git metadata rather than visible `.data/.gitignore` convention).
- Moving all repo data to `~/.local/share/devops-cli` (breaks shared-worktree `.data` design).
- Writing `CACHEDIR.TAG` (causes backup tools to skip `.data`, which holds review history and run records).
