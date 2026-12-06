# Design

## Decisions
- Add `_has_active_mode_flag(leaf_cmd, leaf_ctx)` in `src/devops_cli/core/command_resolver.py` inspecting parsed option values whose CLI flags intersect `{"--dry-run", "--plan", "--confirm"}` so option values matching flag names (such as `--name --dry-run`) still receive `--dry-run` when needed.
- Update `_build_forwarded_args(..., has_mode_flag=None)` so `resolve_proxy_dry_run` passes the parsed `has_mode_flag`, while direct callers of `_build_forwarded_args` scan tokens before `--` for `--dry-run`, `--plan`, or `--confirm` and return the tokens unchanged if any mode flag is present.
- Keep `_one_mode` strict on explicit multiple mode flags even when `DEVOPS_CLI_DRY_RUN=true`.

## Rejected alternatives
- Weakening `_one_mode` when `is_dry_run()` is true: hides real conflicts between explicit user flags (`--plan` + `--confirm`) or `--dry-run` + `--confirm`.
- Changing individual roadmap commands separately: duplicates logic when `_build_forwarded_args` in the shared resolver is the single injection point.
