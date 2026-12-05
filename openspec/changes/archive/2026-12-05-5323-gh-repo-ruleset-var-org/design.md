# Design

## Decisions
1. **Explicit Typer commands mirroring `gh` options**: Mirror `gh repo` (`view`, `list`, `edit`, `archive`, `unarchive`, `rename`, `autolink list|view|create|delete`, `deploy-key list|add|delete`), `gh ruleset` (`list`, `view`, `check`), `gh variable` (`list`, `get`, `set`, `delete`), and `gh org` (`list`) as explicit `@dry_run_class("request-plan")` commands, mapping `-h`/`--help` via `CONST_HELP_OPTION_NAMES` (exposing `--homepage` without `-h` on `gh repo edit`).
2. **Registry-level agent write guard**: Add `require_passthrough_write_access(tool_path: str)` in `src/devops_cli/core/passthrough.py` checking `get_passthrough_entry(tool_path).mode == "write"` and `is_agent_caller()`, called at the top of each new write command before building `gh` argv or a dry-run plan.
3. **Sub-group `help=` wiring**: Pass `help=` on every `app.add_typer(...)` call in `src/devops_cli/commands/gh.py` so both `devops gh --help` and `DocGenerator` render each group's own summary from `HELP.gh.*` and `HELP.pr.app`.

## Rejected alternatives
- **Wrapping `gh repo delete`**: Rejected because `repo delete` is in `NEVER_WRAPPED` and must remain excluded.
- **Read-only `gh variable`**: Rejected because `#5323` approves the full `gh variable` group (`list`, `get`, `set`, `delete`) with `set` and `delete` gated by the agent write guard.
- **Reusing `github/api_guard.py`**: Rejected because `api_guard` classifies HTTP routes for `devops gh api` whereas pass-through verbs use subcommand contracts in `REGISTRY`.
