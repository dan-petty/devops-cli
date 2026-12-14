# Proposal: #9913

## Why

Each `uv sync` in a new agent worktree copies the whole `.venv`, about 1.4 GB, and these copies fill the devcontainer disk (#9913). The worktrees are in `.data/agent/worktrees/`, on the `devops-cli-data` volume. The uv cache is `~/.cache/uv`, on the `global-devcontainer-home` volume. A hardlink cannot go from one volume to another, and ext4 has no copy-on-write clone, so uv copies each file. The image also sets `UV_LINK_MODE=copy` as an `ENV` of the `venv` stage, and the running container keeps it.

#4248 removed `UV_CACHE_DIR` together with five cache volumes, because those volumes were for a workspace on a slow Windows mount. It did not look at the link from the cache into a worktree on another volume.

## What Changes

- `.devcontainer/devcontainer.json` sets `UV_CACHE_DIR` to `${containerWorkspaceFolder}/.data/cache/uv` in `containerEnv`. The cache is then on the volume of the worktrees. This adds no volume and no mount.
- `.devcontainer/Dockerfile` sets no `UV_LINK_MODE` in the `ENV` of the `venv` stage. The two uv steps with a cache mount pass `--link-mode copy`, as the root `Dockerfile` does.
- `docs/DEVCONTAINER_USAGE.md` says where the uv cache is and why, and that the `.venv` of the main checkout still gets copies.
- The requirement "The workspace devcontainer mounts no cache volume" keeps its ban on cache volumes and allows `UV_CACHE_DIR` only on the `.data` volume.

## Capabilities

- Modified: `devcontainer-workspace-image`.

## Impact

- After a rebuild of the container, a new worktree `.venv` adds about 25 MB, not 1.4 GB.
- The new cache fills once, about 1.3 GB. The old cache in `~/.cache/uv` stays, because other devcontainers share the home volume.
- The `.venv` of the main checkout is on the workspace mount, so uv still copies there and prints a warning when it installs packages.
- The change fits one pull request: two configuration files, one document and one spec delta.

## Feasibility

Measured on 2026-12-14 in the devcontainer (uv 0.13.15, ext4, separate podman volumes for `/workspaces`, `.data`, `/home/vscode` and `/tmp`):

- A file in `site-packages` of a worktree `.venv` had a link count of 1. `UV_LINK_MODE=hardlink uv pip install` with the cache in `~/.cache/uv` printed `Failed to hardlink files; falling back to full copy`.
- The cache and a venv were on the `.data` volume. Both the default mode and `hardlink` linked the files (link count 2 and 3) and printed no warning. With the venv on the workspace mount, both modes copied and warned.
- `UV_CACHE_DIR=.data/cache/uv uv sync --all-groups --all-extras` (no `UV_LINK_MODE`) in a new worktree: exit 0, no warning, link count 2. The cache took 1,348 MB. The `.venv` added 25 MB on top of it (`du -sm` of the cache, then of the cache and the `.venv` together).

## Existing Tool Considered

uv's own cache and link modes (`UV_CACHE_DIR`, `--link-mode`) and the `containerEnv` of the Dev Containers specification. No tool to add, and the change deletes no internal code.
