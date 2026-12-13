# Proposal: #9738

## Why

`devops tf drift` exits 0 when it reads no state (#9738). In a directory with no `.terraform` folder, or when `read_state` returns None, the command prints only "State unavailable (run tofu init)." and exits 0. With `--json`, the report has `state_present: false` and the exit code is also 0. The command did no drift check, but a caller that reads only the exit code sees "no drift". The help of the command gives exit 1 for a state read error.

Cause at `origin/main` c753ca1c1: `tf_drift` calls `_emit_state_unavailable` and returns, with no `typer.Exit(1)`, when `is_directory_initialized` is false (`src/devops_cli/commands/tf.py:766`) and when `read_state` returns None (`src/devops_cli/commands/tf.py:779`). `read_state` returns None when the OpenTofu binary does not start and when `tofu show -json` writes no output (`src/devops_cli/tf/analysis.py:470`, `:477`).

## What Changes

- `devops tf drift` keeps the warning and the JSON report of the two no-state paths, and exits 1 on both.
- The help of the command names "No state read" under exit code 1, and `devops docs generate` writes it to `docs/commands/tf.md`.
- `devops tf graph` keeps its own no-state path: it is no part of #9738.
- The change alters the exit code of a command, so it carries a spec delta for `terraform-state-drift`.

## Capabilities

- `terraform-state-drift`: MODIFIED requirement "Uninitialized directory reports state unavailable".

## Impact

- `src/devops_cli/commands/tf.py`, and `docs/commands/tf.md` through `devops docs generate`.
- Tests: `tests/tf/test_tf_analysis.py`.
- A workflow that runs `devops tf drift` on a root with no state now fails, as it must: it checked nothing.
- The change fits one pull request, with #9739 and #9748, which change the same files.

## Feasibility

- `git show origin/main:src/devops_cli/commands/tf.py` at c753ca1c1: lines 765-767 and 778-780 return after `_emit_state_unavailable`, and lines 750-753 give the exit codes of the help.
- `tests/tf/test_tf_analysis.py` at `origin/main`: `test_cli_drift_warns_when_state_absent` and `test_cli_commands_support_dry_run` assert exit 0 for `tf drift` in a directory with no `.terraform`. The new tests fail on the code of `origin/main` with `assert 0 == 1`.

## Existing Tool Considered

No tool applies: the change sets the exit code of one devops-cli command with `typer.Exit`, which the command already uses for its other error paths. Build cost: about 20,000 tokens and 20 minutes elapsed.

Internal code that the change deletes: the two `return` statements after `_emit_state_unavailable` in `tf_drift`.
