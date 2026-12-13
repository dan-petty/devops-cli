# Tasks

## Criteria

- `devops tf drift` on a directory with no `.terraform` exits 1, and the output holds "State unavailable (run tofu init).".
- With `--json`, the same case exits 1, and the report has `state_present: false`.
- A fake `tofu show -json` that exits 0 and writes no output, in a directory with `.terraform`, gives exit 1.

## 1. tf drift exits 1 when it reads no state

Kind: behavior.

- [x] 1.1 In `tests/tf/test_tf_analysis.py`, make `test_cli_drift_warns_when_state_absent` and `test_cli_commands_support_dry_run` expect exit 1 for `tf drift`. Add `test_cli_drift_json_without_state_exits_one` and `test_cli_drift_exits_one_when_tofu_show_writes_no_state`.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_tf_analysis.py`
- [x] 1.2 In `tf_drift` of `src/devops_cli/commands/tf.py`, raise `typer.Exit(1)` after `_emit_state_unavailable` on both paths. Name "No state read" under exit code 1 in the help, and regenerate the documents.
  - Verification: `$ uv run pytest -n 4 -q -p no:randomly tests/tf/test_tf_analysis.py tests/commands/test_tf_dry_run.py`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up (after the merge)

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
