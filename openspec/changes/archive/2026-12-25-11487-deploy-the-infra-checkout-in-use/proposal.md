# Proposal: deploy-cloud uses the infra checkout it runs in

## Why

Issue #11487. `devops tf deploy-cloud` in an infra clone under the `repos/` folder of a workspace uses `tf/examples/<provider>` of the workspace. It stops when that folder does not exist, and applies the wrong configuration when it does.

This change replaces a part of decision 2 of #6679. The design gives the reason.

## What Changes

- `src/devops_cli/commands/tf.py`: `deploy_cloud` takes its root from `find_repo_root`. The guard against an empty state compares with each folder of `related_checkouts`.
- `src/devops_cli/core/repo.py`: the new function `related_checkouts` gives the other checkouts that can hold an untracked file that the nearest one lacks. `main_worktree_root` gives the same result as before.
- `src/devops_cli/tf/analysis.py`: `holds_local_resource_state` can leave out a state file of zero bytes. The guard asks for that only in the checkout that deploys.
- `src/devops_cli/lang/en/messages.py`: the warning names the checkout that holds the state, which is not always the main checkout. It says to deploy there, and to move the state only when no deploy runs there. It no longer names a remote backend, because the state file that a migration leaves still stops the deploy.
- The change fits one pull request.

## Capabilities

### Modified Capabilities

- `tf-deploy-cloud`: two MODIFIED requirements name the infra checkout, and four ADDED requirements state which folder that is, what the guard does, which checkouts it compares and what counts as a state.

## Impact

- A deploy in a clone uses the clone. A state that an earlier deploy in the clone kept in the workspace makes the command stop or ask, until a person moves the state.
- A first deploy of a clone asks when the workspace around it holds a local state of the same provider, also when the two are not related.
- Below a workspace, each linked worktree of a clone now has its own example folder. Before, all of them used the folder of the workspace. The change of #11489, in the same pull request, makes the guard compare them with each other.
- The shared data folder does not move.

## Feasibility

The premise was confirmed on 2026-12-25 at commit c82aac0e8, with a `tofu` on PATH that only prints its folder and arguments. In a clone below a workspace that holds `tf/examples/aws`, `--auto-approve` starts `tofu init` and `tofu apply` in the workspace. With `find_repo_root` alone, a worktree of the clone starts both with an empty state while the clone holds `terraform.tfstate`. No real plan or apply ran.

## Existing Tool Considered

`git worktree list --porcelain` gives the main checkout, but it starts a process, and the dry run of this command starts none. It fails in a worktree whose git directory is gone, and it does not name the workspace. A remote backend with state locking is the tool that removes this risk, and the guard lets a checkout pass when its related checkouts hold only the cached settings of such a backend and no state file. The examples have no backend.
