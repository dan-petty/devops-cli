# Tasks

## 1. The hooks of the clones

Kind: behavior. Changes: `src/devops_cli/devcontainer/own_clones.py`, `src/devops_cli/commands/devcontainer.py`, `src/devops_cli/devcontainer/devcontainer_plans.py`, `tests/commands/test_devcontainer_clone_hooks.py`.

- [x] 1.1 Write the tests of an own clone, a clone of another owner, a clone with no configuration, and a failure in the first of two clones, which fail on the base
  - Verification: `$ uv run pytest -n 0 tests/commands/test_devcontainer_clone_hooks.py`
- [x] 1.2 Add the choice of the own clones and the step of `post-start`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_clone_hooks.py tests/commands/test_devcontainer.py`

## 2. Documents

Kind: other.

- [x] 2.1 Say in `CONTRIBUTING.md` and `docs/DEVCONTAINER_USAGE.md` which clones get their hooks
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
