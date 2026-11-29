# Design

## Decisions
- **Enforce freshness in `resolve_environment` for `infra.repos` checkouts only**: Trees resolved via `--k8s-dir` or the current working repository's profile represent explicit user choices and skip the check. Checking inside `resolve_environment` guarantees every command receives warnings or refusals consistently.
- **Local git reads only through `run_subprocess(..., local_read=True)`**: Run `git -C <checkout> config --get core.bare`, `branch --show-current`, `rev-parse --abbrev-ref --symbolic-full-name @{upstream}`, `rev-list --left-right --count HEAD...@{upstream}`, and `status --porcelain` with `check=False` and `local_read=True`. If git cannot read the directory (e.g., an empty `.git` placeholder in tests), treat it as unreadable and return the tree cleanly.
- **Emit warnings to stderr with `print_warning(..., prefix=False, to_stderr=True)`**: Keeps stdout machine-parseable (`--json` / `--format`) on read commands while surfacing repair instructions on stderr.
- **Accept `write: bool = False` on `resolve_environment` and `load_cluster_secrets_table`**: Mutating commands pass `write=not (dry_run or is_dry_run())` (and `not plan` for commands with `--plan`), so dry runs and plans warn and proceed while live runs exit 1 before touching the cluster.

## Rejected alternatives
- **Use GitPython or pygit2**: Violates the single `run_subprocess` git seam enforced across `src/`.
- **Check freshness separately inside each CLI command**: Invites drift when new commands read the environment tree.
- **Block reads on stale checkouts**: Read and dry-run commands must still succeed and warn on stderr.
