# Tasks

## 1. The agent files of a repos workspace

Kind: behavior. Changes: `src/devops_cli/devcontainer/agent_files.py`, `src/devops_cli/commands/devcontainer.py`, `src/devops_cli/templates/claude_workspace_mcp.json.j2`, `tests/commands/test_devcontainer_agent_files.py`.

- [x] 1.1 Write the tests of the files, the links, the repair of a link, a foreign clone, a folder with no clones and `init --agent-files`, which fail on the base
  - Verification: `$ uv run pytest -n 0 tests/commands/test_devcontainer_agent_files.py`
- [x] 1.2 Move the scaffold of `init` and `post-start` to `agent_files.py`, and add the repos workspace, the links and the option
  - Verification: `$ uv run pytest -n 4 tests/commands/test_devcontainer_agent_files.py tests/commands/test_devcontainer.py`
- [x] 1.3 Write the tests of a Python project that holds clones and of a git checkout that holds clones, then make the links depend on the clones only
  - Verification: `$ uv run pytest -n 0 tests/commands/test_devcontainer_agent_files.py -k "python_project or git_checkout or another_path"`
- [x] 1.4 Add the test that each skill is in one of the two groups
  - Verification: `$ uv run pytest -n 0 tests/invariants/test_skills.py`

## 2. Documents

Kind: other.

- [x] 2.1 Describe the repos workspace and the option, and generate the reference again
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
