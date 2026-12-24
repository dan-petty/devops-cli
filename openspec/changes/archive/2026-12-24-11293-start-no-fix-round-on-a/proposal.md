# Proposal

## Why

The watch row starts a fix-checks or a fix-conflict Job for a pull request whose branch holds a commit by a person. The `prepare` container of the Job refuses that branch in its guard (`check_authors`), so the pod does no work, the Job ends with the message "It has a commit by `<person>`, not by the App" and no result line, and the watch row reads the round as lost (#11293). The Service adds no work to the work of a person, so the refusal is correct; the fault is that the row finds it out only with a Job.

## What Changes

- The watch row decides whether it starts a fix unit by the rule that the Job guard uses, before it starts one. When a commit of the pull-request branch past the default branch has an author other than the login of the App (`service.github_app.bot_login`), the row starts no fix-checks Job and no fix-conflict Job for that pull request. A clean merge by a person is no such commit (#3392).
- One predicate decides both: `other_author(authors, bot)` in `src/devops_cli/git/branch_authors.py` returns the first author that is not the App, and `branch_person_author(source, branch, *, operation, fetch=True)` in `src/devops_cli/roadmap/clone_git.py` gives the same answer for a branch of the clone. The guard `check_authors` and the selection of `implement` call `other_author` in place of their own comparison, so the row and the guard cannot drift apart.
- `WatchState` takes the field `branch_author`, and `due_steps` returns no `DueStep.FIX_CHECKS` and no `DueStep.FIX_CONFLICT` while it holds an author. Every other step of the verdict stays.
- The row reads the head branch of a pull request from the clone only when a fix step would otherwise be due, and only for a same-repo pull request. The row `watch` becomes a clone row (`needs_clone=True`) and gets its clone through `_job_clone("watch", clone_path)`, as the rows `metrics`, `stage`, `cleanup`, `open` and `incident` do. A read that fails logs a WARNING and leaves the Job to the guard of its `prepare` container.
- For a pull request that it skips this way, the row posts one pull-request comment that says why no fix round runs, with the marker `<!-- devops roadmap watch person-branch -->` of the new `CommentJob.WATCH_PERSON_BRANCH`, in the shape of `CommentKind.STATE`. A later round finds the comment by its key line and posts no second one.
- The census of the code that starts a fix unit in the watch row, from the plan run (`git grep -n "FixDue(\|FixConflictDue(" -- src/devops_cli/roadmap/watch_row.py`): 3 sites. `watch_row.py:641` (fix-checks of a roadmap pull request) and `watch_row.py:644` (fix-conflict of a roadmap pull request) and `watch_row.py:1134` (fix-conflict of a pull request that has no roadmap item). Each of the three is restricted: each one appends its fix unit only when its step is still in `due_steps`, which the branch author removes. No site is left as it is.
- Code deleted: the two inline comparisons `next((author for author in authors if author != bot), None)` of `src/devops_cli/git/worktree_add.py:485` and `src/devops_cli/roadmap/implement/implement.py:527`.
- The behavior of the Service changes: the row starts fewer Jobs, reads the clone, and posts a comment. The change carries a spec delta in `roadmap-watch-row`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None. The rule that the row applies belongs to the capability that already holds the routing of the watch row.

### Modified Capabilities

- `roadmap-watch-row`: four requirements are added. "Skip a fix unit for a branch with a commit by a person", "One comment that says why no fix round runs", "An App-only branch keeps its fix round" and "The watch row and the prepare guard share the branch-author rule".

## Impact

- `src/devops_cli/git/branch_authors.py` (the shared predicate `other_author`), `src/devops_cli/git/worktree_add.py` and `src/devops_cli/roadmap/implement/implement.py` (they call it), `src/devops_cli/roadmap/clone_git.py` (`branch_person_author`).
- `src/devops_cli/roadmap/steps/watch.py` (`WatchState.branch_author`, `due_steps`).
- `src/devops_cli/roadmap/watch_row.py` (the clone read, the skip, the comment, the module docstring).
- `src/devops_cli/roadmap/run.py` (`needs_clone=True` on the row `watch`, `_run_watch_adapter` gives the clone to `watch_round`, the docstring of `NO_MODEL_ROWS`).
- `src/devops_cli/lang/en/messages.py` (one message for the comment), `src/devops_cli/config/constants.py` (one marker), `src/devops_cli/roadmap/stores/comment_registry.py` (one `CommentJob` and its `CommentSpec`).
- Tests: `tests/roadmap/steps/test_roadmap_due_steps.py`, a new `tests/roadmap/test_roadmap_watch_person_branch.py`, a new `tests/git/test_branch_authors.py`, `tests/roadmap/test_roadmap_run_checkout.py` (the row `watch` in the list of rows that fail without a clone).
- Documents: `docs/ROADMAP_WORKFLOW.md` (the row `watch` starts no fix unit for a branch with a commit by a person and posts one comment).
- No new dependency, no manifest, no cluster change.
- Cost per round: one `git fetch` of the head branch for each pull request that a fix step would otherwise take, and no fetch when no fix step is due. A round whose clone read fails costs the Job that the guard of `prepare` refuses, as today.

## Feasibility

**Premise verdict:** holds

The premise was confirmed on the tree of `origin/main` at commit `c1fbacd90` (`git --version` 2.55.0, `openspec --version` 2.4.1):

- The refusal lives in the guard of the Job, not in the watch row: `clone_branch` calls `check_authors(issue, branch, person_authors([BIN_GIT, "-C", str(path)], log))` at `src/devops_cli/roadmap/phases/checkout.py:63`, and `check_authors` raises `MESSAGES.repos.worktrees_add_held_by_author` ("Issue {issue} is held by the branch origin/{branch}. It has a commit by {author}, not by the App ({bot}).") at `src/devops_cli/git/worktree_add.py:485-490`. The message matches the message of the three Jobs of the issue.
- The watch row reads no branch author: `git grep -n "branch_authors\|person_authors\|check_authors" -- src/devops_cli/roadmap/watch_row.py` prints nothing, and `git grep -n "_job_clone\|clone" -- src/devops_cli/roadmap/watch_row.py` prints only the unused parameter `repo_dir` at `watch_row.py:1631`. The row appends its three fix units at `watch_row.py:641`, `:644` and `:1134` from `due_steps(state)` alone.
- The row `watch` sets no `needs_clone` (`src/devops_cli/roadmap/run.py:1187-1192`), so the clone of the lane never reaches it today.
- The guard rule is `person_authors` (`src/devops_cli/git/branch_authors.py:22`) with the clean-merge rule (`_is_clean_merge`, `branch_authors.py:33`), and then the first author that is not `service.github_app.bot_login`. That comparison is written twice, at `src/devops_cli/git/worktree_add.py:485` and `src/devops_cli/roadmap/implement/implement.py:527`.
- `CommentKind.STATE` writes one comment and edits it in place, and posts nothing when the body is equal (`src/devops_cli/roadmap/stores/job_comments.py:143-163`), so no local memory is necessary for the one-time note. The registry holds no `watch` comment of this kind yet (`git grep -n "CommentJob.WATCH" -- src/ tests/` prints only its `CommentSpec` at `src/devops_cli/roadmap/stores/comment_registry.py:183`).
- The head branch is available at both places that call the row (`node.get("headRefName")` at `watch_row.py:1273`, `pull_status.head_ref` at `watch_row.py:1398`), and the clone path reaches a row through `_job_clone` (`src/devops_cli/roadmap/run.py:701`).

## Existing Tool Considered

The alternatives check of the issue records the verdict none: the need is a logic change in the Service's own watch row and in the guard that it must agree with, and the searches found no external tool or library that covers it. The change reuses git through the clone that the Service already keeps (`clone_git.branch_authors`), the GitHub comment writer (`post_client_job_comment`), and the comment registry. No new library, no new adapter. The internal code that it deletes is the second copy of the branch-author comparison at `src/devops_cli/roadmap/implement/implement.py:527` and the one at `src/devops_cli/git/worktree_add.py:485`.
