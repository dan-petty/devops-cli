# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write a failing test that a fake `tofu` child that exits 0 has its stdout and stderr shown by each verb.
  Verification: `$ uv run pytest -q -n0 tests/commands/test_tf.py -k succeeds`
- [x] 1.2 Show the output in `_run_tofu`, and keep `devops tf output` on its own printing.
  Verification: `$ uv run pytest -q tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/tf`

## 2. Documents

- [x] 2.1 No document changes: the command help does not describe the output.
  Verification: `$ uv run devops docs check`
