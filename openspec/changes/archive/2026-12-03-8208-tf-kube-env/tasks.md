# Tasks

## 1. Behavior

Kind: behavior. Code.

- [x] 1.1 Write tests for `tf_child_env` and for each command that reads state
  - Verification: `$ uv run pytest tests/tf/test_env.py`
- [x] 1.2 Add `src/devops_cli/tf/env.py`, use it in the commands and in `converge`
  - Verification: `$ uv run pytest tests/tf tests/commands/test_tf.py`

## 2. Documents

- [x] 2.1 Describe the environment of an OpenTofu child in SECURITY.md
  - Verification: `$ git diff --stat SECURITY.md`
