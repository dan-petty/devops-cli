# Tasks

## 1. Keep the generated file out of git

Kind: other.

- [x] 1.1 Remove `.agents/mcp_config.json` from the index and name it in `.gitignore`
  - Verification: `$ ! git grep -n /workspaces/devops-cli -- .agents`
- [x] 1.2 Add the test of a start in a clone at another path
  - Verification: `$ uv run pytest -n 0 tests/commands/test_devcontainer_agent_files.py`

## 2. Documents

Kind: other.

- [x] 2.1 Name the three copies for Antigravity in `docs/DEVCONTAINER_USAGE.md`
  - Verification: `$ uv run devops docs check`
