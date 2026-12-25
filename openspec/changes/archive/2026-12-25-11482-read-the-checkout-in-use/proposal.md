# Proposal: The code maps and the MCP paths use the checkout they run in

## Why

`devops ai repomap`, `devops ai diagram`, `devops ai ast graph` and the path check of the MCP server take their root from `find_worktree_root`. For a clone under the `repos/` folder of a workspace, and for a linked worktree of the clone, this function gives the workspace. The commands then read the workspace and not the clone, and an MCP tool gives the file of the same name in the workspace.

## What Changes

- `src/devops_cli/ai/repomap.py`, `src/devops_cli/ai/diagram.py`, `src/devops_cli/ai/ast/graph.py` and `src/devops_cli/ai/mcp/path_confinement.py`: use `find_repo_root` in place of `find_worktree_root`.
- `src/devops_cli/core/repo.py`: the docstring of `find_repo_root` says how the two functions differ. `find_worktree_root` and its other callers do not change.

## Capabilities

### New Capabilities

- `ai-checkout-root`: which folder the code maps read when a person names none.

### Modified Capabilities

- `mcp-tool-path-confinement`: one ADDED requirement that names the work tree of the server.

## Impact

An MCP server that runs in a clone refuses a path of the workspace around the clone, which it accepted before when the workspace held `.git` or `pyproject.toml`. A command that runs in a submodule reads the submodule, and not the checkout around it. A command or a server that runs in the workspace folder behaves as before. No server accepts a path that it refused before.

## Feasibility

The premise was confirmed with command output on 2026-12-25, in a worktree of a clone below a workspace that holds a `pyproject.toml` and no `.git`. `devops ai repomap --json` gave no result in 100 s, and 87 files in 5.4 s in a clone outside of the workspace. The path check resolved `pyproject.toml` to the file of the workspace.

## Existing Tool Considered

`git rev-parse --show-toplevel` starts a process, fails outside git, and gives a wider folder for a project with no `.git` below a Git repository. `find_repo_root` (`src/devops_cli/core/repo.py`) starts no process and covers these cases, so the change adds no function.
