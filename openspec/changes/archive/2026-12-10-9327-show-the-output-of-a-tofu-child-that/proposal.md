# Proposal: #9327

## Why

`devops tf init`, `plan`, `apply`, `destroy`, `validate`, `fmt`, `import`, `state`, `show` and `force-unlock` captured the output of their `tofu` child and printed only a header and a success line. A person who ran `devops tf plan` saw no plan, and `devops tf state list` listed no resource. The node `plan-stack` of `github-settings-drift` showed no plan when `tofu plan` exited 0 (#9327).

## What Changes

`_run_tofu` in `src/devops_cli/commands/tf.py` writes the stdout of a child that exits 0 to stdout and its stderr to stderr. `devops tf output` passes `show=False`, since it reads the stdout itself and prints it in the format of the caller. A child that exits non-zero keeps the error path of #9323.

## Capabilities

### Modified Capabilities

- `tf-passthrough`: a new requirement, a successful child shows its output.

## Impact

- `src/devops_cli/commands/tf.py`
- `tests/commands/test_tf.py`

## Feasibility

Confirmed with a fake `tofu` that writes a line and exits 0: before the change, the output of `devops tf validate` held only the header and the success line.

## Existing Tool Considered

The `write_stdout` and `write_stderr` helpers of `devops_cli.output` cover the need. No library is added.
