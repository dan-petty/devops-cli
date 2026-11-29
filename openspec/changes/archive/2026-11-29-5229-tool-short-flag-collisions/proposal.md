# Proposal: #5229

## Why

Five wrapper commands bind short flags whose names belong to different options on the underlying tools (`trivy`, `pytest`, `k6`, `stern`, and `gh`). Users who expect `-t`, `-f`, `-c`, `-s`, or `-l` to carry the wrapped tool's meaning hit silent option mismatches, and no automated check catches future short-flag collisions across wrapper commands.

## What Changes

- Remove conflicting short flags from five existing wrapper commands while preserving every long option name:
  - `devops scan trivy` (`src/devops_cli/commands/scan.py`): `--type` drops `-t`; `--format` drops `-f`.
  - `devops test run` (`src/devops_cli/commands/test_cmd.py`): `--changed` drops `-c`.
  - `devops test load` (`src/devops_cli/commands/test_cmd.py`): `--summary-export` drops `-s`.
  - `devops k8s stream-logs` (`src/devops_cli/commands/k8s/diagnostics.py`): `--tail` drops `-t`.
  - `devops gh metrics` (`src/devops_cli/commands/gh.py`): `--limit` drops `-l`.
- Add `src/devops_cli/core/tool_short_flags.py` to record pinned tool versions and tool short-flag mappings (`trivy`, `pytest`, `k6`, `stern`, `gh`), walk the Typer command tree, and report any wrapper short flag whose long option or devops-owned meaning disagrees with the wrapped tool.
- Regenerate command reference documentation under `docs/commands/`.

## Capabilities

### Modified Capabilities

- `tool-passthrough-registry`: Enforce alignment between wrapper short flags and underlying tool short-flag definitions, and remove conflicting short flags on wrapped tool commands.

## Impact

- Long options on all five commands stay unchanged.
- Users of `-t`/`-f` on `devops scan trivy`, `-c` on `devops test run`, `-s` on `devops test load`, `-t` on `devops k8s stream-logs`, and `-l` on `devops gh metrics` pass the corresponding long option (`--type`, `--format`, `--changed`, `--summary-export`, `--tail`, `--limit`).
- Automated tests validate both existing wrapper commands and synthetic collision scenarios.

## Feasibility

Verified directly against installed binaries (`trivy 0.76.2`, `pytest 9.2.0`, `gh 2.106.0`), `src/devops_cli/config/commands.py`, and live Typer parameter inspection (`module_click_command`). `devops gh pages builds` referenced during triage no longer exists in `src/devops_cli/commands/gh.py`. Dependency `#4840` is closed and zero open pull requests modify `src/devops_cli/commands/gh.py`.

## Existing Tool Considered

Building the collision check on top of `devops_cli.core.command_resolver.module_click_command` and Click/Typer `params` introspection reuses the project's existing CLI loader without executing subprocesses or adding dependencies. Hand-writing a static AST scanner was rejected as brittle (~2x effort to trace Typer decorators and parameter aliases vs. ~1h using `module_click_command`).
