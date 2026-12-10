# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests for a plan that exits 2 with a warning, and with no warning.
  Verification: `$ uv run pytest -q -n0 tests/commands/test_tf.py -k exits_two`
- [x] 1.2 Write the stdout of a failed child that also wrote stderr.
  Verification: `$ uv run pytest -q tests/commands/test_tf.py tests/tf`

## 2. Documents

- [x] 2.1 No document changes.
  Verification: `$ uv run devops docs check`
