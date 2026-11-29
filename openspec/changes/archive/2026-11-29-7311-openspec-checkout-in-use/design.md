# Design

## Decisions
- Use `find_gate_root()` from `src/devops_cli/core/repo.py` for `openspec new`, `openspec archive`, and `openspec check`, and handle `GitOperationError` cleanly in those CLI commands.
- Check `get_repo_origin_name(root)` inside `new_cmd` whenever `--repo` is supplied, before invoking `scaffold_change()` or querying GitHub. Refuse both a missing `origin` remote (naming `--repo` and stating the checkout has no origin) and a differing `origin` remote (naming both repositories).
- Leave `openspec regenerate` on `find_worktree_root()` so its workspace-scoped behavior stays unchanged.

## Rejected alternatives
- Adding a new `find_checkout_root()` helper: `find_gate_root()` already implements nearest-checkout resolution.
- Moving the `--repo` origin guard into `scaffold_change()`: keeping command option validation in `new_cmd` avoids coupling the pure library helper to CLI policy while blocking writes before GitHub or disk mutations run.
- Changing `openspec regenerate` as well: outside the reported commands and scope of #7311.
