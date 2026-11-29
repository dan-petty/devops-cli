# Design

## Decisions
- **Fix once in `OTelTyper.add_typer`**: When `help is None` on an eager `Typer` registration, pass `typer_instance.info.help` to `super().add_typer(...)`. Because `typer_instance.info.help` holds `Default(None)` (`DefaultPlaceholder`) when unset on the sub-app, Typer's own 6-level priority chain (`add_typer`, callback `help=`, `Typer(help=...)`, and docstrings) continues to work without duplicating help strings across 37 call sites.
- **Document `ssh register`**: Give `ssh.register` in `src/devops_cli/commands/ssh.py` a docstring so both groups and leaf commands have non-empty help lines everywhere in the tree.
- **Recursive Click tree test**: Walk `devops_cli.main.app`, resolving lazy proxy groups and nested `UsageTaggedGroup` instances, and fail if any visible command or group lacks a non-empty `get_short_help_str()`.

## Rejected alternatives
- **Pass `help=...` at all 37 `add_typer` call sites**: Rejected because it duplicates strings already declared on sub-apps and leaves future `add_typer` calls vulnerable.
- **Keep `OTelTyper.add_typer` unchanged and patch help in docs generator**: Rejected because runtime `devops <group> --help` would still show blank rows.
