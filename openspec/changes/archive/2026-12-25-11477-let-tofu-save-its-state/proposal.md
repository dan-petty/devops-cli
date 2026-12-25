# Proposal: let a stopped tofu save its state

## Why

Issue #11477. One Ctrl+C, the limit of 1800 s and a SIGTERM to `devops` each stop a `tofu` child before it can save its state. The resource in flight then exists in the cloud and is not in the state, and the lock can stay.

## What Changes

- `src/devops_cli/core/process.py`: `run_subprocess` gets the option `interrupt_grace`. Each stop of such a child starts with one SIGINT and that time to end. Its captured output goes to files, not to pipes.
- `src/devops_cli/tf/access.py`: `tf_interrupt_grace` gives the time for a `tofu` command that writes the state, and none for each other command.
- `src/devops_cli/commands/tf.py` and `src/devops_cli/tf/converge.py` pass it to their `tofu` children. After a stop, `commands/tf.py` shows the output of such a child.
- `src/devops_cli/ai/mcp/dispatcher.py`: a call of `devops tf apply` waits longer than the nested `devops`.
- `src/devops_cli/config/defaults.py`: the two times, 600 s and 630 s.
- `ARCHITECTURE.md`: the option, and the limits of the MCP call.

## Capabilities

### Modified Capabilities

- `process-seam`: two ADDED requirements, for the option and for the output of its child.
- `tf-passthrough`: one ADDED requirement for the commands that write the state.
- `mcp-tool-timeout`: one ADDED requirement for `tf_apply`.

## Impact

- A run at its limit can go on for up to 600 s more. Such a run can take 2400 s in place of 1800 s.
- A captured child with the option has no controlling terminal. A helper of `tofu` that asks on `/dev/tty` fails.
- The output of such a child is in the temporary folder while it runs, in files with no name that only the user can open.
- A captured `tofu` that writes the state survives a `devops` that SIGHUP or SIGKILL ends, and goes on to its end. Before, the SIGHUP of the terminal or its next line of output ended it, and the lock stayed.
- No other caller of `run_subprocess` changes. The commands that only read stop as before.

## Feasibility

The premise was confirmed on 2026-12-25 at commit b81868ee5, with real signals and a `tofu` script that follows the signal rules of OpenTofu 1.13.11. Nine ways to change the state were stopped in three ways each. No run had its change in the state. No real plan or apply ran.

## Existing Tool Considered

`core/process.py` already starts a `git` child with the token in a session of its own and sends it SIGINT first, with 0.25 s to end. This change gives that way a time that the caller sets. `subprocess` of Python sends no signal to a child at a timeout but SIGKILL.
