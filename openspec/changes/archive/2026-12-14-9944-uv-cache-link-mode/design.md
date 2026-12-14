# Design

## Decisions

- Keep `UV_LINK_MODE=copy` in the image. It is the right mode for each container whose uv cache is not on the mount of its checkout, and the image does not know where a child repository puts its cache.
- Set `UV_LINK_MODE=hardlink` in the `containerEnv` of this repository only, next to `UV_CACHE_DIR`. Its agent worktrees and its cache are on the `.data` volume, so the hardlink works there.
- Put the cache in `.data/uv-cache`, not in `.data/cache/`. `devops workspace clean` prunes only the folders of `PRUNED_SUBDIRECTORIES`, and `uv-cache` is not one of them. uv's own command `uv cache prune` removes unused entries.
- Set both variables in `containerEnv`, not `remoteEnv`, so that each process of the container uses them, also a process outside VS Code.

## Rejected alternatives

- Keep the image without `UV_LINK_MODE` and set `UV_LINK_MODE=copy` in `src/devops_cli/templates/devcontainer.json.j2`: a child repository warns until it takes the template update, and each other user of the image warns too.
- Add `uv-cache` handling to `devops workspace clean`, or remove `cache` from its walk: the cache does not belong in a folder that clean prunes, and the change to clean affects every other cache.
- `link-mode` in `[tool.uv]` of `pyproject.toml`: the right mode depends on where the workspace puts its cache, and the project file does not know this. `UV_CACHE_DIR` is in `containerEnv`, so the mode goes next to it.
