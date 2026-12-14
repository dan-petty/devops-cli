# Tasks

## 1. Configuration

- [x] 1.1 Set `UV_LINK_MODE=copy` in the `ENV` of the `venv` stage of `.devcontainer/Dockerfile` again
  - Verification: `$ grep -c 'UV_LINK_MODE=copy' .devcontainer/Dockerfile`
- [x] 1.2 Set `UV_CACHE_DIR` to `${containerWorkspaceFolder}/.data/uv-cache` and `UV_LINK_MODE` to `hardlink` in `containerEnv` of `.devcontainer/devcontainer.json`
  - Verification: `$ jq -e '.containerEnv | (.UV_CACHE_DIR | endswith("/.data/uv-cache")) and .UV_LINK_MODE == "hardlink"' .devcontainer/devcontainer.json`
- [x] 1.3 Prove the link from the new cache into a new venv on the `.data` volume: no `Failed to hardlink` line, and a link count of 2 or more
  - Verification: `$ UV_CACHE_DIR=/workspaces/devops-cli/.data/uv-cache UV_LINK_MODE=hardlink UV_PROJECT_ENVIRONMENT=/workspaces/devops-cli/.data/agent/scratch/venv uv sync --all-groups --all-extras --frozen 2>&1 | grep -c 'Failed to hardlink'; stat -c %h /workspaces/devops-cli/.data/agent/scratch/venv/lib/python3.15/site-packages/typer/main.py`

## 2. Documents

- [x] 2.1 Describe the new cache path and the two link modes in `docs/DEVCONTAINER_USAGE.md`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: rebuild the devcontainer after the merge (`Dev Containers: Rebuild Container`).
- Pending an agent: after the rebuild, run `printenv UV_CACHE_DIR UV_LINK_MODE`, then `uv sync --all-groups --all-extras` in a new worktree in `.data/agent/worktrees/`, and post in one comment on #9944 the two values, the count of `Failed to hardlink` lines (0) and the link count of `site-packages/typer/main.py` in the worktree (2 or more).
- Pending an agent: after the release that carries this change, run `podman run --pull=always --rm --entrypoint printenv ghcr.io/dan-petty/devops-cli/devcontainer:latest UV_LINK_MODE` and post the result, which must be `copy`, in one comment on #9944.
