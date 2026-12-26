# Tasks

## 1. The checks and the command

Kind: behavior. Changes: `src/devops_cli/devcontainer/doctor.py`, `src/devops_cli/commands/devcontainer.py`, `src/devops_cli/devcontainer/devcontainer_plans.py`, `tests/commands/test_devcontainer_doctor.py`.

- [x] 1.1 Write a test for each state of each check, for the exit code, for the planted credential and for the files before and after a run, which fail on the base
  - Verification: `$ uv run pytest -n 0 tests/commands/test_devcontainer_doctor.py`
- [x] 1.2 Add the checks, the command, its plan and the line of `post-start`
  - Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_doctor.py tests/commands/test_devcontainer.py`

## 2. Documents

Kind: other.

- [x] 2.1 Describe the checks, add the command to the steps for a new workstation, and generate the reference again
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
