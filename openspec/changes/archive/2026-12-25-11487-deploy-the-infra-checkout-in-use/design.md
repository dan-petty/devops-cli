# Design

## Decisions

1. **Replace the function that decision 2 of #6679 names.** That decision keeps `find_worktree_root(Path.cwd())`, with the reason "no setting names the infra checkout, and the issue asks for the working folder". The rule still holds: the working folder selects the checkout, and no setting names it. The function does not follow the rule. Its docstring says that repositories cloned under `repos/` resolve to the workspace. Before #6679 the configurations were in `tf/aws` of this repository, which is the workspace (`git ls-tree 7344d29e8^ -- tf/aws`). #6679 moved them to the infra repository, which `devops repos` puts under `repos/`. The design of #6679 does not mention this case. #7369 and #7311 moved the gate and `devops openspec` off this function after that decision.
2. **Keep the second part of decision 2.** The guard stays, because an infra checkout can have linked worktrees.
3. **The guard looks at each checkout that can hold the state.** `related_checkouts` climbs from the checkout to the workspace, and gives each folder on that way. For each linked worktree on that way it also gives the checkout at the same place in the main checkout, and climbs from there to its workspace. Thus a worktree that lies outside of the workspace finds the workspace too, and a clone or a submodule in a linked worktree finds its counterpart. These hold each folder that the guard looked at before. A deploy that the guard stopped before now starts only when the checkout that it runs in holds a state of its own.
4. **The workspace counts.** Before this change, a deploy in the clone ran in `tf/examples/<provider>` of the workspace and kept its state there. A clone with no state then plans to create each resource again. A question too many costs one answer, and a question too few costs real infrastructure.
5. **A state file of zero bytes counts only in the other checkouts.** The safe side is always the stop. OpenTofu creates `terraform.tfstate` when it takes the lock, before the plan (`internal/states/statemgr/filesystem.go`). The file stays empty through the plan, the approval question and the first seconds of a first apply. A deploy from another checkout at that moment creates each resource again, so the file counts there. A killed first apply and `tofu init -migrate-state` (`internal/command/meta_backend.go`) can leave such a file too. The guard cannot know which cause applies, so the warning never says to delete the file. In the checkout that deploys, the file gives an empty state, so it does not count, and the guard compares with the others. A file that holds a state with no resources still counts, as before.
6. **`main_worktree_root` keeps its result.** The shared data folder depends on it (#612, #617). Its last step moves into a function that `related_checkouts` uses too.

## Rejected alternatives

- **Replace the root only.** In a worktree of the clone, `test_the_empty_state_guard_stops_a_clone_and_its_worktrees[worktree-clone]` then gives exit code 0 and two started processes.
- **Compare with the main checkout of the same clone only.** The cases `clone-workspace`, `worktree-workspace` and `stale-clone` of that test then give exit code 0 and two started processes.
- **Change `main_worktree_root`.** It moves the shared data folder of each clone below a workspace.

## Risks

- This change alone does not see a state in another linked worktree of the clone. Below a workspace that is new, because all worktrees of a clone used the folder of the workspace. The change of #11489 closes it in the same pull request.
- In a linked worktree of a submodule, the guard does not find the submodule, because the shared git directory does not lie in it.
- The guard reads `terraform.tfstate` only. It does not see the state of a named OpenTofu workspace in `terraform.tfstate.d`, as before.
- A deploy from a checkout with a remote backend still stops while a related checkout holds a local state. The remote state can be empty, so the command cannot know that the deploy is correct. The empty file that a migration leaves in a related checkout stops the deploy too. The person then runs without `--auto-approve` and answers the question.
