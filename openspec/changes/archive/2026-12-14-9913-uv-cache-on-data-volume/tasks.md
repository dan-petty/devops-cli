# Tasks

## 1. Configuration

- [x] 1.1 Set `UV_CACHE_DIR` to `${containerWorkspaceFolder}/.data/cache/uv` in `containerEnv` of `.devcontainer/devcontainer.json`
  - Verification: `$ jq -e '.containerEnv.UV_CACHE_DIR' .devcontainer/devcontainer.json`
- [x] 1.2 Remove `UV_LINK_MODE=copy` from the `ENV` of the `venv` stage, and pass `--link-mode copy` to the uv steps with a cache mount
  - Verification: `$ grep -c -- '--link-mode copy' .devcontainer/Dockerfile`
- [x] 1.3 Prove the link from the cache in a new worktree
  - Verification: `$ UV_CACHE_DIR=/workspaces/devops-cli/.data/cache/uv env -u UV_LINK_MODE uv sync --all-groups --all-extras`

## 2. Documents

- [x] 2.1 Describe the uv cache in `docs/DEVCONTAINER_USAGE.md`
  - Verification: `$ uv run devops docs check`
