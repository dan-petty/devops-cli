# Proposal: #5456

## Why
37 command-group entries across `devops` help output show no description even though the sub-app already defines `help=`, and `devops ssh register` defines no help text either. Agents running `devops gh -h` or similar parent help pages see blank rows and must issue extra help calls on each child group.

## What Changes
- Fix `OTelTyper.add_typer` in `src/devops_cli/core/cli.py` to forward `typer_instance.info.help` when the caller omits `help=` (`help is None`), preserving explicit `help=` overrides and Typer callback fallbacks.
- Add a docstring to `register` in `src/devops_cli/commands/ssh.py` so every command and group in the CLI tree has help text.
- Add `tests/core/test_cli_group_help.py` to test implicit sub-app help, explicit override precedence, and a full recursive CLI tree walk requiring zero empty help lines.
- Regenerate `docs/CLI_REFERENCE.md` and command docs with `uv run devops docs generate`.

## Capabilities
- `docs-cli-reference` (modified)

## Impact
- `src/devops_cli/core/cli.py`: `OTelTyper.add_typer`.
- `src/devops_cli/commands/ssh.py`: `register` docstring.
- `docs/CLI_REFERENCE.md` and `docs/commands/*.md`: regenerated command help output.
- `tests/core/test_cli_group_help.py`: regression and full-tree help tests.

## Feasibility
Confirmed against `typer` (`solve_typer_info_help` and `solve_typer_info_defaults` in `typer.main`): Typer checks Priority 1 (`not isinstance(typer_info.help, DefaultPlaceholder)`) before falling back to Priority 2 (`callback.help`), Priority 3 (`typer_instance.info.help`), or docstrings. Because `OTelTyper.add_typer` declared `help: str | None = None` and forwarded `help=None`, Typer treated `None` as an explicit Priority 1 override and returned `""` instead of reading `typer_instance.info.help`. Forwarding `typer_instance.info.help` when `help is None` preserves `DefaultPlaceholder` and restores the fallback. Running the recursive tree walk on `origin/main` confirmed all 37 blank `UsageTaggedGroup` entries plus `devops ssh register`.

## Existing Tool Considered
`fastapi/typer` (`https://github.com/fastapi/typer`) is already in use. Its `solve_typer_info_help` handles `Default(None)` properly when callers omit `help=`; the bug comes from `OTelTyper.add_typer` substituting plain `None`. Fixing `OTelTyper.add_typer` and enforcing it with a tree walk takes ~0.08M tokens and near-zero keep cost.
