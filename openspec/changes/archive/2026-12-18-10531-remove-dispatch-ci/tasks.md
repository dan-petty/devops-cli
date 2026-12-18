# Tasks

## 1. Remove the option

Kind: behavior. Reads: `src/devops_cli/commands/pr.py`, `src/devops_cli/github/branch_update.py`, `tests/commands/test_pr_update.py`. Changes: the same files, `src/devops_cli/lang/en/help.py`, `src/devops_cli/lang/en/messages.py`, `src/devops_cli/config/defaults.py`.

- [x] 1.1 Add the check that `--dispatch-ci` is not in the help text of `update-branch`, and remove the tests of the dispatch.
  - Verification: `$ uv run pytest tests/commands/test_pr_update.py`
- [x] 1.2 Remove the option, `build_dispatch_ci_cmd`, the poll and dispatch code, the messages, the help text and the constants.
  - Verification: `$ uv run pytest tests/commands/test_pr_update.py`

## 2. Documents

- [x] 2.1 Regenerate the command documents, `docs/MCP_TOOLS.md` and the MCP tool listing snapshot.
  - Verification: `$ uv run devops docs check`
