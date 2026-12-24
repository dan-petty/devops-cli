# Design

## Context

See `proposal.md` for why the row wastes a Job. The state that shapes the approach:

- The refusal is a guard of the Job that runs before any code of the pull request: `clone_branch` with `authors=True` calls `check_authors(issue, branch, person_authors([BIN_GIT, "-C", str(path)], log))` (`src/devops_cli/roadmap/phases/checkout.py:61-63`). The guard reads the authors of the commits that `origin/<branch>` holds past the default branch, leaves a clean merge by a person out (`_is_clean_merge`, `src/devops_cli/git/branch_authors.py:33`), and refuses the first author that is not `service.github_app.bot_login` (`src/devops_cli/git/worktree_add.py:485-490`).
- The same comparison is written again in the selection of `implement` (`src/devops_cli/roadmap/implement/implement.py:527`). Two copies of one rule can drift.
- The watch row decides with the pure function `due_steps(state)` (`src/devops_cli/roadmap/steps/watch.py:478`). Its callers append a fix unit at three places: `fix_due` (`src/devops_cli/roadmap/watch_row.py:641`), `conflict_due` (`:644`) and the conflict unit of a pull request that has no roadmap item (`:1134`).
- The watch row holds no clone: `needs_clone` is absent from its `JobRow` (`src/devops_cli/roadmap/run.py:1187-1192`), and the `repo_dir` argument of `watch_round` (`watch_row.py:1631`) is unused. A row that reads the clone declares it and takes the path from `_job_clone` (`run.py:701`); the test `test_each_row_that_reads_the_job_clone_declares_it` (`tests/roadmap/test_roadmap_run_checkout.py:374`) refuses a row that does not.
- The head branch is read already: `headRefName` of the GraphQL node (`watch_row.py:1273`) and `head_ref` of the REST status (`watch_row.py:1398`).
- One comment that a row keeps up to date is a `CommentKind.STATE` job comment: `write_job_comment` finds the comment of the same job, kind and key, edits it only when the body changed, and posts nothing when the body is equal (`src/devops_cli/roadmap/stores/job_comments.py:143-163`). Each comment kind of the row has its own `CommentJob` and marker: `PRE_MERGE`, `DRAFT_READINESS`, `PR_CONFLICTS` (`src/devops_cli/roadmap/stores/comment_registry.py:180-183`).

## Goals / Non-Goals

**Goals:**

- One predicate answers "is there a commit of the branch that a person wrote", and the watch row and the guard of `prepare` both call it.
- The row reads the branch only when a fix unit would otherwise be due, so a round without a failing or conflicting pull request runs no git command, as today.
- The skip and the note are assertable offline: `due_steps` in a pure test, and the row in a test with a real clone (`stage_repo`, `tests/support/roadmap_stage.py:93`, `:120`).

**Non-Goals:**

- The guard of `prepare` stays as it is. It still refuses a commit that a person pushes between the read of the round and the start of the Job.
- The row does not change which pull requests it reviews, marks ready or synchronizes. A review Job writes no commit to the branch, so the review path stays as it is.
- The row stops the item of a delivery draft that no actor takes (`DueStep.STOP`, `steps/watch.py:437`) as it does now. The change removes the two fix steps only.
- No new store key, no manifest, no cluster change, no new dependency. The clone of the lane already exists for the other clone rows of the same lane.

## Decisions

### One predicate for the branch author, called by the row and by the guard

`other_author(authors, bot)` in `src/devops_cli/git/branch_authors.py` returns the first author of `authors` that is not `bot`, and None when `bot` wrote every commit. With `bot` None it returns the first author, because no author is the App's then. `branch_person_author(source, branch, *, operation, fetch=True)` in `src/devops_cli/roadmap/clone_git.py` reads `branch_authors(source, branch, ...)` (`clone_git.py:74`) and gives it to `other_author` with `service.github_app.bot_login`. `check_authors` (`src/devops_cli/git/worktree_add.py:485`) and `_branch_reason` of `implement` (`implement.py:527`) call `other_author` in place of their own comparison, and each keeps its own message for the case of no configured App.

`branch_person_author` keeps the default `fetch=True` of `branch_authors`: the row must judge the branch as it is at the start of the round. A stale `origin/<branch>` of the clone would keep the row on the old authors and start a Job that the guard refuses, which is the fault of the issue.

### The row reads the clone, and it becomes a clone row

A branch holds a commit by a person by the rule of `person_authors`, and that rule runs `git merge-tree --write-tree` on each merge commit (`branch_authors.py:38`). The list of commits of a pull request that GitHub returns gives the authors and the parents, but it gives no answer to whether a merge changed a file, so the row cannot apply the rule from the API alone. The clone is the one place where the rule can run: the row reads `branch_person_author(clone, head_ref, ...)` with `operation="roadmap.watch"`.

The row therefore declares `needs_clone=True` in `NO_MODEL_ROWS` (`run.py:1187-1192`) and `_run_watch_adapter` takes the path from `_job_clone("watch", clone_path)` (`run.py:848`, `:701`), as the rows `metrics`, `stage`, `cleanup`, `open` and `incident` do. `watch_round` takes the clone as a new keyword argument `clone: Path \| None = None` and keeps it in `_WatchContext`. The argument is optional so that the tests that call `watch_round` without a clone keep their behavior: no clone is no read and no skip. The adapter always gives one, and a dry run gives none because a dry run sends no request and reads no clone.

### The skip sits in `due_steps`, and the row fills the fact

`WatchState` takes the field `branch_author: str | None = None`. `due_steps` computes its steps as it does now and, while `branch_author` is not None, leaves out `DueStep.FIX_CHECKS` and `DueStep.FIX_CONFLICT`. Every other step stays. That puts the rule in the one pure function that decides due work (ADR 0049) and lets a table test in `tests/roadmap/steps/test_roadmap_due_steps.py` prove it with no git and no GitHub.

The row keeps the read out of the pure function, because a read costs a fetch. In `_evaluate_pull` the row builds the state as it does now, computes `verdict` and `due_steps`, and reads the branch only when `due_steps` names `FIX_CHECKS` or `FIX_CONFLICT`. When the read gives an author, the row replaces the state with `dataclasses.replace(state, branch_author=author)`, computes `due_steps` again, and posts the note. The three places that append a fix unit read `steps` and `due_steps(state)`, so each one sees the skip. `_evaluate_pull` and `_evaluate_non_roadmap_conflict` take a new keyword argument `head_ref: str` from the read that already holds it.

The read is skipped for a cross-repository pull request (a fork branch is no branch of the clone's `origin`) and for an empty head branch name. A `GitOperationError` of the read, such as a branch that GitHub no longer lists, logs a WARNING and gives None: the unit stays and the guard of the `prepare` container refuses the Job, as it does today. That is the fail-open side, and the guard is its backstop.

### One comment of its own marker, kept in place

A new `CommentJob.WATCH_PERSON_BRANCH` with the marker `<!-- devops roadmap watch person-branch -->` (`CONST_ROADMAP_WATCH_PERSON_BRANCH_MARKER` in `src/devops_cli/config/constants.py`, its `CommentSpec` in `comment_registry.py`) writes one `CommentKind.STATE` comment with the key `person_branch` on the pull request through `post_client_job_comment`, as `_post_draft_readiness_comment` (`watch_row.py:849`) and `_hold_pre_merge` (`:1202`) do. The body is `MESSAGES.roadmap.watch_person_branch_comment`, which names the pull request, the branch and the author and says why no fix round runs. The marker is GitHub state: a later round, another lane or a restart finds the comment by its key line and posts no second one, and a branch whose new commit is another person's edits that one comment. The message names no bot login, so it reads the same with no configured App.

The row posts the note in the same call that skips the unit, so no separate ledger field is necessary and no comment is posted for a pull request that gets its fix round.

## Rejected alternatives

- **A second author check in the watch row.** Two copies of one rule let the row start a Job that the guard refuses, which is the fault of the issue; the comparison is already written twice (`worktree_add.py:485`, `implement.py:527`). The change moves both copies into `other_author`.
- **The commit authors of the GitHub API in place of the clone.** The rule leaves a clean merge by a person out, and that decision runs `git merge-tree --write-tree` on the two parents (`branch_authors.py:38`). A commit list of the API gives the author and the parents only, so a "commit by a person" that comes from the API would skip the fix round of a branch whose only person commit is an "Update branch" merge. The test `test_a_merge_of_main_into_the_branch_is_no_commit_of_a_person` (`tests/roadmap/steps/test_roadmap_step_fix_conflict.py:1039`) holds that rule.
- **A clone read that fails to skip the unit.** A failed read is no proof that the branch is the App's, and the guard of `prepare` already refuses the branch. Skipping on a failed read would take the fix round from a branch that the guard accepts.
- **Reuse `CommentJob.WATCH`.** Its marker `<!-- devops roadmap watch -->` is described as the marker of the one comment for each head in ADR 0021 (`docs/adr/0021-…md:177`), and every other comment of the row has its own job and marker (`comment_registry.py:180-183`). Two kinds of comment under one marker cannot be told apart by a reader of the pull request.
- **A comment on the item issue.** The branch belongs to the pull request, and the item comment can stand apart from the branch that it describes.
- **A pull-request label, or local memory in the watch row.** A label changes shared roadmap state and needs a cleanup when the branch changes. Local memory in the ledger or in the row loses the fact at a restart and posts the note again. The hidden marker of the comment is GitHub state and matches ADR 0047.
- **A combinator over the whole table of pull requests, skipping the per-pull read.** The row would fetch every open branch of the repository each round, including the requests that it reviews, marks ready or synchronizes and that need no author.

## Risks / Trade-offs

- A round of the row now needs the clone of its lane. A clone that cannot be made fails the round, as it fails the rows `metrics`, `stage` and `cleanup`. Mitigation: the clone is the one of the lane and the other rows of the lane need it too, so the round fails on the same cause either way.
- One `git fetch` of the head branch for each pull request whose fix unit is due. Mitigation: the read runs only when `due_steps` names a fix step, so a round with no failing or conflicting pull request runs no git command; the number of such pull requests is small because a unit keeps a live pull request out of the rounds.
- With no configured `service.github_app.slug`, `bot_login` is None: every commit then counts as a person's, so the row skips the fix unit and posts the note where the guard refuses with "The setting service.github_app.slug is not set". The row of a repository with no App starts no fix Job in either case.
- ADR 0021 (`docs/adr/0021-…md:177`) keeps the sentence that `<!-- devops roadmap watch -->` is the marker of the one comment for each head. The new marker leaves that sentence as the record of the verdict comment and does not change it.

## Open Questions

- A delivery draft whose branch has a commit by a person still stops its item through `DueStep.STOP` when no actor owns the failed check (`steps/watch.py:437`). The issue asks for no fix Job and one note; whether such an item should reach Status Blocked at all can be a later item.
- A review Job posts comments and writes no commit to the branch, so `review_due` still holds for a branch with a commit by a person. If a person's branch should get no review round either, that is a separate rule.
