# Tasks

## 1. A run that asks for an approval

Kind: behavior.

- [x] 1.1 Add the tests of a run that asks with a terminal and with none, of a run that asks nothing and of a failed run to `tests/commands/test_tf.py`. The tests of a run that asks fail before the change.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_tf.py`
- [x] 1.2 Add the tests of the time limit, of Ctrl+C and of an agent with a pseudo terminal. They fail before the change.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_tf.py -k "asks or slow_answer or ctrl_c"`
- [x] 1.3 Give the terminal of a person to a child that asks for an approval, and an empty input when there is none. Set no limit on the answer, and leave Ctrl+C to `tofu`.
  - Verification: `$ uv run pytest -n 4 -q tests/commands/test_tf.py tests/commands/test_tf_dry_run.py tests/tf`
