# Proposal: Five commands use the checkout they run in

## Why

Issue #11485. `devops uv`, `devops new`, `devops test run`, `devops scan complexity` and Kube-linter take their root from `find_worktree_root`. For a clone under the `repos/` folder of a workspace, and for a linked worktree of the clone, this function gives the workspace. The commands then change, test or name the files of the workspace.

## What Changes

- `src/devops_cli/commands/uv.py`, `src/devops_cli/commands/new.py`, `src/devops_cli/commands/test_cmd.py`, `src/devops_cli/security/complexity.py` and `src/devops_cli/security/kubelinter.py`: use `find_repo_root` in place of `find_worktree_root`, which does not change.
- `src/devops_cli/security/kubelinter.py`, `src/devops_cli/security/pluto.py` and `src/devops_cli/security/kubeconform.py`: name a manifest by its path from the root that holds the target of the scan, as `devops scan complexity` does.
- The change fits one pull request.

## Capabilities

### New Capabilities

- `command-checkout-root`: which folder `devops uv`, `devops test run` and two scans use.

### Modified Capabilities

- `new-command-scaffold`: one ADDED requirement that names the checkout that the scaffold writes into.

## Impact

- Kubeconform and Pluto name a manifest with `manifest_location` of Kube-linter, so their findings hold the path in the clone too.
- In a scan of a repository, a manifest below a nested `pyproject.toml` has its path from the root of the repository. It had the path from the nested folder, so its finding could name a file that does not exist. The fingerprint of such a finding changes.
- A command that runs in a submodule uses the submodule.
- In a clone with no `.python-version`, `devops uv python-install` asks for a version.
- In a clone with no `pyproject.toml`, `uv` starts in the clone and finds the project of the workspace by its own search, so `devops uv sync` still syncs the workspace there.
- A review of a clone under `repos/` keeps its Kube-linter and Pluto findings. It rejected them before with `path-not-in-commit`.
- A command that runs in the workspace folder uses the workspace as before, and a scan of the workspace folder still names a file of a clone by `repos/<owner>/<name>/...`. A scan that names a clone as its target gives the paths in the clone.

## Feasibility

The premise was confirmed on 2026-12-25 at commit c82aac0e8, with a `uv` on PATH that prints its folder. In a Git clone below a workspace that holds a `pyproject.toml` and no `.git`, `devops uv sync`, `lock`, `run` and `python-install` start in the workspace. `devops new command sample hello` in a clone that holds `src/devops_cli/commands/sample.py` says that the group has no module, and writes into the workspace when the workspace holds that module.

## Existing Tool Considered

`git rev-parse --show-toplevel` starts a process, and gives no root for a project with no `.git`. `find_repo_root` (`src/devops_cli/core/repo.py`) starts no process and exists, so the change adds no function and deletes none.
