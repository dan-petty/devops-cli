# devcontainer-workspace-image Specification

## MODIFIED Requirements

### Requirement: The workspace devcontainer mounts no cache volume
`.devcontainer/devcontainer.json` SHALL mount no volume on `.venv`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache` or `.uv` of the workspace. It SHALL set `UV_CACHE_DIR` in `containerEnv` to `.data/uv-cache` of the workspace, and `UV_LINK_MODE` to `hardlink`. This folder is on the `devops-cli-data` volume, outside the folders that `devops workspace clean` prunes. A `uv sync` in an agent worktree then links its packages from the cache.

#### Scenario: No mount targets a cache folder
- **WHEN** a person runs `findmnt -rn -o TARGET` in the workspace container
- **THEN** no target is the folder `.venv`, `.mypy_cache`, `.pytest_cache`, `.ruff_cache` or `.uv` of the workspace
- **AND** `printenv UV_CACHE_DIR UV_LINK_MODE` prints the path of `.data/uv-cache` of the workspace and `hardlink`

#### Scenario: A worktree links its packages from the cache
- **WHEN** a person runs `uv sync --all-groups --all-extras` in a new worktree in `.data/agent/worktrees/` of the workspace container
- **THEN** uv prints no `Failed to hardlink` warning
- **AND** a file in the `site-packages` of the worktree has a link count of 2 or more
