# Proposal: show the plan before tofu asks for an approval

## Why

Issue #11486. Without `--auto-approve`, `devops tf apply`, `devops tf destroy` and `devops tf deploy-cloud` show no plan and no question. The output of `tofu` appears after the person has typed the answer. A person who types `yes` approves a plan that they did not see.

This change replaces a part of the decision of #9327. The design gives the reason.

## What Changes

- `src/devops_cli/commands/tf.py`: `_run_tofu` gives the terminal of a person to a child that asks for an approval. With no terminal on stdin, or when an agent runs the command, the child reads an empty input and its output is captured.
- The same function: the time limit of 1800 s does not end a run that a person answers, and Ctrl+C on the terminal is left to `tofu`.
- `src/devops_cli/lang/en/errors.py`: the error of such a run says that the output is above.

## Capabilities

### Modified Capabilities

- `tf-passthrough`: two ADDED requirements for a run that asks for an approval, and two MODIFIED requirements that limit the error text to a captured child.

## Impact

- `yes | devops tf apply <directory>` stops and applies nothing. `--auto-approve` and `--plan-file` are the ways to apply with no terminal.
- On the terminal, the output of `tofu` does not go through the secret mask of devops-cli. Only `tofu` hides the values that it knows as sensitive. A captured run stays masked.
- The span of a failed run that asked has the error flag and the exit code, but no error sample.
- The arguments of `tofu` and the dry run do not change.

## Feasibility

The premise was confirmed on 2026-12-25 at commit 22d53d9ec in a pseudo terminal, with a `tofu` that waits 3 s, prints a plan, asks and reads. All three commands show the plan only after the answer, and no colour. With an open pipe on stdin, `apply` waits until it is stopped. With a `tofu` that follows the signal rules of OpenTofu 1.10.6, the time limit and one Ctrl+C each end an apply that has begun, and the state then misses the resource. No real plan or apply ran.

## Existing Tool Considered

`run_subprocess(capture_output=False)` gives a child the terminal in `devops k8s logs`, `devops uv` and `devops kustomize`. It covers the need. A pseudo terminal that shows and records the output, such as `pexpect` or `ptyprocess`, needs a new dependency and code for the size of the window and for signals.
