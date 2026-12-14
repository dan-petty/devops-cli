# Design

## Decisions

- Put the uv cache on the `.data` volume, in `.data/cache/uv`. The agent worktrees are on that volume, so uv links each package from the cache. `.data/cache` is already the cache folder of devops-cli.
- Set `UV_CACHE_DIR` in `containerEnv`, not `remoteEnv`, so that each process of the container uses the same cache, also a process outside VS Code.
- Leave `UV_LINK_MODE` unset in the running container. uv's default mode (`clone`) falls back to a hardlink on ext4 with no warning. The two build steps with a cache mount pass `--link-mode copy`, because the mount is gone after the step. This is the form of the root `Dockerfile`.

## Rejected alternatives

- `UV_LINK_MODE=hardlink` in `containerEnv`: it gives the same result as the default on the `.data` volume and the same warning on the workspace mount.
- `cache-dir` in `[tool.uv]` of `pyproject.toml`: a relative path gives each worktree a cache of its own, and an absolute path breaks CI and the Service image.
- A cache on the home volume next to a symlink in each worktree: a hardlink still cannot go from one volume to another.
- A volume for the cache: #4248 removed the cache volumes, and a new volume is a new mount that is not the volume of the worktrees.
