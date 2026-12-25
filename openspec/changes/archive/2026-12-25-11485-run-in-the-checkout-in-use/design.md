# Design

## Decisions

- **The clone is the root of each of the five.** `uv` manages the environment of one project, pytest runs the tests of one checkout, and a finding names a file of the checkout that holds it. `manifest_location` says so in its docstring (#2098).
- **`devops new` writes into the checkout it runs in.** The scaffold edits `src/devops_cli` of a devops-cli checkout. In a clone of another project, the plan stops before a write, because `plan_command` and `plan_test` read the module below the same root.
- **A manifest takes its root from the target of the scan.** With the root of each manifest, a scan of the workspace gives `k8s/app.yaml` of two clones the same path, and `devops scan report` merges their findings.
- **The decision of #612 changes for these commands.** #612 kept a clone under `repos/` on the workspace for the gate and the shared data, and #7369 changed that for the gate. The shared data uses `main_worktree_root`, which does not change.
- **Use `find_repo_root`.** `find_worktree_root` starts at the same nearest folder and only climbs, so the new root is the same folder or a folder inside it.

## Rejected alternatives

- **Change `find_worktree_root`.** `tests/commands/test_repos.py` asserts the workspace for a clone, and #7369 kept it for the commands of the workspace.
- **Use `find_gate_root`.** It raises an error outside git. The fixture `repo` of `tests/commands/test_new.py` is a project with a `pyproject.toml` and no `.git`, and `devops new` works there.
