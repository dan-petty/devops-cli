# Proposal: #9378

## Why

`tofu plan -detailed-exitcode` exits 2 when the plan holds changes. The error of #9323 holds the stderr of the child, or its stdout when stderr is empty. A provider warning on stderr thus hid the plan on stdout, and the drift Workflow showed no plan when it found drift (#9378).

## What Changes

`_run_tofu` in `src/devops_cli/commands/tf.py` writes the stdout of a failed child when the child also wrote stderr. The error keeps the stderr. With no stderr, the error already holds the stdout, so nothing is written twice.

## Capabilities

### Modified Capabilities

- `tf-passthrough`: a new requirement, a failed child keeps its stdout beside its stderr.

## Impact

- `src/devops_cli/commands/tf.py`
- `tests/commands/test_tf.py`

## Feasibility

Confirmed with a fake `tofu` that writes a plan and a warning and exits 2: before the change, the output held the warning only.

## Existing Tool Considered

The `write_stdout` helper of `devops_cli.output` covers the need. No library is added.
