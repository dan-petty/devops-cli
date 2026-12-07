# Proposal: #8966

## Why
devops-cli writes relative data under `.data/` in the main worktree of each repository where commands run. It also creates `.data/agent/scratch` in clones during the implement and fix-checks steps. Only devops-cli's own repository ignores `.data/*` in its root `.gitignore`, so `git status` shows untracked files under `.data/` in other repositories.

## What Changes
- Add `ensure_data_gitignore` in `src/devops_cli/core/repo.py` to create `<data_root>/.gitignore` with `# Automatically created by devops-cli.\n*\n` via exclusive create (`open(..., "x")`), cached per resolved root via `functools.cache` and cleared in `reset_repo_caches()`.
- Call `ensure_data_gitignore(data_root)` in `resolve_data_path` when `data.dir` is relative, not in untrusted-tree mode, and the resolved path falls under that relative data root.
- Call `ensure_data_gitignore(clone.path / ".data")` before creating `.data/agent/scratch` in `implement_phases.py` and `fix_checks_phases.py`.
- Make `OsvScanner.snapshot_digest` lazy so importing `devops_cli.security.registry` does not call `resolve_data_path` before data settings are isolated or used.
- Update `DataConfig.dir` description and `docs/CONFIGURATION.md` generator text, then regenerate docs.

## Capabilities
- `data-dir-gitignore`: Self-ignoring `.gitignore` creation for relative `.data/` directories created by `resolve_data_path`, implement/fix-checks scratch steps, and related documentation.

## Impact
Every repository in which devops-cli resolves or creates a relative `.data/` folder automatically receives `.data/.gitignore` without modifying the repository's root `.gitignore`, while preserving any existing `.data/.gitignore` and skipping absolute `DEVOPS_CLI_DATA_DIR` and user data roots.

## Feasibility
Confirmed against `src/devops_cli/core/repo.py`, `src/devops_cli/roadmap/implement/implement_phases.py`, `src/devops_cli/roadmap/steps/fix_checks_phases.py`, `src/devops_cli/security/osv_scanner.py`, `src/devops_cli/config/settings.py`, and `docs/CONFIGURATION.md`.

## Existing Tool Considered
No external library is needed. Matches the self-ignoring `.gitignore` pattern used by pytest, Ruff, and mypy using Python standard library exclusive file creation (`open(..., "x")`). Estimated build cost: ~40k tokens and 1.5 hours.
