# Proposal: #9944

## Why

#9936 (#9913) put the uv cache of this repository on the `.data` volume, so an agent worktree links its packages from the cache. It has two defects (#9944):

- It removed `UV_LINK_MODE=copy` from the `ENV` of the `venv` stage of `.devcontainer/Dockerfile`. A child repository uses the same published image, and its uv cache is `~/.cache/uv` on the home volume, which is not the mount of its checkout. On Linux, uv's default mode `clone` falls back to a hardlink, then to a copy with a warning. So each `uv sync` that installs packages in a child repository prints `Failed to hardlink files; falling back to full copy`.
- It put the cache in `.data/cache/uv`. `devops workspace clean` deletes each top entry of `.data/cache/` that is older than 7 days, which can be the whole cache. It also refuses the data folder when `.data/cache/` holds a git repository, and uv keeps each git dependency as a repository in `git-v2/`.

## What Changes

- `.devcontainer/Dockerfile` sets `UV_LINK_MODE=copy` in the `ENV` of the `venv` stage again, as before #9936, and the two uv steps no longer pass `--link-mode copy`.
- `.devcontainer/devcontainer.json` sets `UV_CACHE_DIR` to `${containerWorkspaceFolder}/.data/uv-cache` and `UV_LINK_MODE` to `hardlink` in `containerEnv`. A `containerEnv` value overrides the `ENV` of the image, so this repository links and a child repository copies.
- `docs/DEVCONTAINER_USAGE.md` gives the new path, the link mode of this repository and of a child repository, and the uv settings in the workspace file. It also says that the `DevContainer Image` workflow runs only when a person starts it, as it does since #9858.
- The spec of the workspace devcontainer gives the new path and mode. The spec of the image requires `UV_LINK_MODE=copy`.

## Capabilities

- Modified: `devcontainer-workspace-image`, `devcontainer-image-tools`.

## Impact

- A child repository installs with no warning after it pulls the next image.
- This repository uses the new cache after a rebuild of the container. The cache fills once, about 1.4 GB. A worktree `.venv` adds about 25 MB, as with #9936.
- `devops workspace clean` does not delete or walk the new cache.
- A cache in `.data/cache/uv` from #9936 stays until a person deletes it. While an agent worktree is in `.data/`, `devops workspace clean` refuses the data folder (#9948).
- The change fits one pull request: two configuration files, one document and two spec deltas.

## Feasibility

Measured on 2026-12-14 in the devcontainer (uv 0.13.15, ext4):

- The running container has `UV_LINK_MODE=copy` from the image, and the final `project` stage builds FROM the `base` stage, which builds FROM the `venv` stage.
- `UV_CACHE_DIR=/workspaces/devops-cli/.data/uv-cache UV_LINK_MODE=hardlink uv sync --all-groups --all-extras --frozen` into a new venv on the `.data` volume: exit 0, no `Failed to hardlink` line, and a link count of 3 on `site-packages/typer/main.py`. The venv added 25 MB on top of the 1.4 GB cache (`du -sh` of both together).
- A git repository in `cache/uv/git-v2/` of a data folder made `_holds_a_repository` of `src/devops_cli/core/cleanup.py` return true. The same repository in `uv-cache/git-v2/` did not.

## Existing Tool Considered

uv's own settings (`UV_CACHE_DIR`, `UV_LINK_MODE`) and the `containerEnv` of the Dev Containers specification. No tool to add, and the change deletes no internal code.
