# Proposal: #11374

## Why

After a move to a new workstation, no command says what is still missing (#11374). A container started with no error while a clone had no `.venv` and no git hooks, a plugin had no value for a required option, and a path in the settings named the old workstation. Each gap showed up later, as a failure of another task.

## What Changes

- `devops devcontainer doctor` prints a row for each missing thing of six checks: Environment, Git hooks, Settings paths, Credentials, Sign-ins and Plugins. A row has the state, the evidence and the command that fixes it. The commands are complete lines below the table. `--json` gives the same rows. The command exits 1 when a row has the state `fail`.
- `post-start` makes the four checks that need no keyring and no sign-in, and prints one line that names the command when a row fails.
- `docs/DEVCONTAINER_USAGE.md` puts the command in the steps for a new workstation.

The change fits one pull request.

## Capabilities

### New Capabilities

- `devcontainer-doctor`: the checks of a workstation, their states and their fixes.

## Impact

- Source: the new module `src/devops_cli/devcontainer/doctor.py`, the command in `src/devops_cli/commands/devcontainer.py` and its plans.
- The checks use the own clones of #11371.

## Feasibility

**Premise verdict:** holds

- On `origin/main` `d5f4360cf`, `devops devcontainer` has no command that checks a workstation, and `post-start` exits 0 with each gap of the issue.
- `uv sync --all-groups --all-extras --check` (uv 0.13.15) exits 1 with no `.venv` and with an old one, exits 0 in a synced checkout, and writes no file.
- `claude plugin list --json` (Claude Code 2.1.347) gives `errors` for a plugin of the project settings that is not installed. `claude plugin configure <plugin> --json` prints the schema of the options and the names of those with no value, and changes nothing.

## Existing Tool Considered

`claude doctor`, `uv sync --check`, `pre-commit`, `gh auth status` and `kubectl auth can-i` each check one part, and the command starts them. The search of 2026-12-24 in #11374 found no open tool that joins them for a workspace with several clones. The cost is one table of rows: about 400 lines of source.
