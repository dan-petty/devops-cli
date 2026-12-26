# Proposal

## Why

`devops devcontainer import-state` accepts a `--map <old>=<new>` whose new path is no folder on the workstation (#11578). The command then restores the memory notes to a folder that no session reads and reports success. A real dry run on 2026-12-25 exited 0 with `1 added` for a missing new path.

## What Changes

- The import refuses each `--map` new path that is not an existing directory on the workstation. It names the path, exits 1 and writes no file. A dry run applies the same check.
- The non-JSON output of a real import and a dry run names each Claude Code and Kilo memory folder that receives at least one planned file.
- The tests of `import-state` use real directories under `tmp_path` for mapped new paths and prove the refusal and the folder names. The devcontainer usage document describes the new check and output.
- The command output, exit status and messages change, so the change carries a spec delta on `devcontainer-agent-state`.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `devcontainer-agent-state`: add requirements that refuse a mapped new path that is not a directory and name each target memory folder in non-JSON output.

## Impact

- Source: `src/devops_cli/devcontainer/agent_state.py`, `src/devops_cli/commands/devcontainer.py`, `src/devops_cli/lang/en/errors.py` and `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/commands/test_devcontainer_import_state.py`.
- Documentation: `docs/DEVCONTAINER_USAGE.md` and any generated document that `devops docs generate` updates.

## Feasibility

**Premise verdict:** holds

Confirmed at `devops-cli 0.427.0` in this checkout:

- `CheckoutMove.parse` at `src/devops_cli/devcontainer/agent_state.py:169-178` checks only that both paths are absolute. `plan_import` at `src/devops_cli/devcontainer/agent_state.py:338-354` names no check of `move.new`. `rg -n 'is_dir' src/devops_cli/devcontainer/agent_state.py` finds 0 checks.
- The command calls `plan_import` before `apply_import` for both modes at `src/devops_cli/commands/devcontainer.py:1671-1672`.
- A reproduction with `devops devcontainer import-state <archive> --map /workspaces/app=/workspaces/missing --dry-run` exited 0 and printed `A run of <archive> gives: 1 added, 0 replaced, 0 unchanged, 0 kept.`
- `_PROJECT_FOLDERS` at `src/devops_cli/devcontainer/agent_state.py:263-267` has 2 entries, one for Claude Code and one for Kilo. The output change covers both folders.

## Existing Tool Considered

The standard library `Path.is_dir()` from Python covers the new-path check. The alternatives check of #11578 gives verdict `none` and names no external tool. The change adds no dependency or adapter and deletes no internal code.
