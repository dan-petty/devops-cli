# Proposal: #12289

## Why

`devops tf drift` and the drift check of `devops tf converge` run `tofu show -json` with no `-no-color` option. OpenTofu writes color codes to its error text also when a pipe reads it. A failed read thus puts these codes into the terminal text, the JSON report and the error of the command (#12289).

## What Changes

- `read_state` and `read_plan_drift` give `-no-color` to `tofu show -json`.
- The spec names the option for the `tofu plan` of the drift check too, which has it since #12213.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `tf-drift`: the options of the OpenTofu commands of the drift check.

## Impact

- Changed: `src/devops_cli/tf/analysis.py` and `tests/tf/test_tf_analysis.py`.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- With a state file that is no JSON, `devops tf drift <dir> 2>&1 | cat -v` shows `^[[31m` in each line of the error.
- `tofu show -json -no-color` gives the same text with no code.

## Existing Tool Considered

OpenTofu has the option `-no-color`, so no code that removes the codes is necessary.
