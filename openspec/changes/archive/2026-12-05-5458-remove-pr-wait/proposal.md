# Proposal: #5458

## Why
`devops pr wait` and `devops gh pr wait` registered a second `@app.command("wait")` path on `monitor_pr_command` (`src/devops_cli/commands/pr.py`). Before 1.0.0, keeping a second name splits subcommand usage metrics and goes against the single-path rule. Issue #8578 already removed the root `format` and `lint` aliases, leaving `pr wait` as the remaining alias to delete.

## What Changes
- Delete `@app.command("wait")` on `monitor_pr_command` in `src/devops_cli/commands/pr.py`, keeping `monitor` as the sole command path.
- Add `tests/commands/test_pr_wait_removed.py` asserting that `devops pr wait 1` and `devops gh pr wait 1` exit 2 with `No such command 'wait'` and zero subprocess calls.
- Remove `pr wait` / `gh pr wait` cases from `tests/commands/test_pr_dry_run.py` and `tests/commands/test_cli_format_adoption.py`.
- Regenerate CLI documentation (`docs/CLI_REFERENCE.md`, `docs/commands/pr.md`, `docs/commands/gh.md`) with `uv run devops docs generate`, remove the `(or \`devops pr wait <pr_number>\`)` reference in `CONTRIBUTING.md`, and update `openspec/specs/command-dry-run-class/spec.md`.

## Capabilities
- Modified: `command-dry-run-class` (`pr-commands-request-plans` requirement drops `pr wait` from the example command list).

## Impact
- `src/devops_cli/commands/pr.py`, `tests/commands/test_pr_wait_removed.py`, `tests/commands/test_pr_dry_run.py`, `tests/commands/test_cli_format_adoption.py`, `docs/CLI_REFERENCE.md`, `docs/commands/pr.md`, `docs/commands/gh.md`, `openspec/specs/command-dry-run-class/spec.md`.

## Feasibility
Confirmed in `w-5458`: `src/devops_cli/commands/pr.py:876` holds `@app.command("wait")` right below `@app.command("monitor")`; root `format` and `lint` are already absent from `src/devops_cli/main.py`; `docs/SDLC.md` already names `pr monitor` only; `tests/commands/test_pr_wait_removed.py` failed on the base commit with exit code 1 before removing the decorator.

## Existing Tool Considered
No external tool covers deleting a redundant Typer command alias in source code. Cost to build: ~100k tokens and ~1–2 hours; runtime maintenance cost drops.
