# Design

## Decisions

### Exit 1 on both no-state paths

`tf_drift` raises `typer.Exit(1)` after `_emit_state_unavailable` on the two paths: no `.terraform` folder, and a `read_state` that returns None. The warning text and the serialized report (`state_present: false`) do not change. Thus a caller that reads the report gets the same data and a correct exit code. Exit 1 is the code of the help for a state read error. #9323 gave the same code to a failed `tofu show -json` (`src/devops_cli/commands/tf.py`, the `SubprocessError` path of `tf_drift`).

`read_plan_drift` keeps its empty result for a directory with no `.terraform` (requirement "Uninitialized directory result" of `tf-drift`): `tf_drift` stops before it calls that function.

## Rejected alternatives

- Exit 2, the drift code. Rejected: exit 2 tells a caller that the state differs from the infrastructure, but no state was read. The help of the command gives exit 1 for a state read error (`src/devops_cli/commands/tf.py:752` at `origin/main`).
- Make `read_state` raise for a `tofu show -json` with no output. Rejected: `devops tf graph` also calls `read_state` and treats None as "state unavailable", and #9738 changes only `tf drift`.
