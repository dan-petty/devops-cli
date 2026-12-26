# Design

## Context

See `proposal.md` for the motivation. One round of the row is `run_cleanup` (`src/devops_cli/roadmap/steps/cleanup.py:270`). It reads the remote heads and their tips, calls `read_cleanup_round` (`src/devops_cli/roadmap/stage/stage.py:1473`) for the rejected-plan rule, `_reconcile` and `_orphans`, then calls `_app_only` (`src/devops_cli/roadmap/steps/cleanup.py:185`), and then `StageWriter.begin` (`src/devops_cli/roadmap/stage/stage.py:2030`) writes each `Removal` (`src/devops_cli/roadmap/stage/stage.py:900`).

`_remove_staged` (`src/devops_cli/roadmap/stage/stage.py:1669`) deletes the branch with `_delete_rejected_branch` (`src/devops_cli/roadmap/stage/stage.py:1693`), which runs `git push --force-with-lease=refs/heads/<branch>:<tip>` in the clone, and then clears `STAGE_REMOVAL_KEYS`. It closes a pull request only when `Removal.pull` names one. A `Removal` with `pull=None` therefore deletes the branch and closes nothing.

The record of an item names a plan as `recorded_plan` (`src/devops_cli/roadmap/stores/store.py:1534`) gives it: the number of `stage.pr` and the branch of `stage.branch`. `RecordedPlan.is_pull` (`src/devops_cli/roadmap/stores/store.py:1529`) holds the one rule that a pull request is the plan of an item. `closed_plans` (`src/devops_cli/roadmap/stage/stage_rejected.py:227`) is the only reader of a plan pull request status today, at `src/devops_cli/roadmap/stage/stage_rejected.py:243`.

## Goals / Non-Goals

**Goals:**

- Delete the recorded plan branch of an open item whose Status is neither New nor Ready, with the lease on the head commit of the closed plan pull request.
- Keep the item Status, its comments and its `stage.rejected` record as they are.
- Send no GitHub request for a plan pull request whose recorded branch is not on `origin`.

**Non-Goals:**

- Change the rejected-plan path of New and Ready items, the orphan rule, the closed-item rule or the App-only rule.
- Record a new mark in the job record of an item.
- Change `docs/CLUSTER.md` or the text of the alert.

## Decisions

### A new rule function in the cleanup step

`_closed_plan_branches` in `src/devops_cli/roadmap/steps/cleanup.py` takes `(store, repo, source, tips, items, claimed, drafts)` and gives `(removals, failures)`. `run_cleanup` calls it after the removals of `read_cleanup_round`, adds its branches to `claimed`, and then calls `_app_only` with the larger set, so no branch gets two decisions. The rule runs before `_app_only` because it is the more specific rule: it names the recorded plan branch of the item.

The rule takes an item when each of these holds, in this order:

1. `item.state is GitHubState.OPEN` and `item.status` is neither `CONST_ROADMAP_STATUS_NEW` nor `CONST_ROADMAP_STATUS_READY`.
2. `recorded_plan(item)` is not None, so the record names a pull request and a branch of the item.
3. `plan.branch in tips`: the branch is on `origin`. A branch that is gone is skipped here, before any GitHub request.
4. `plan.branch` is not in `claimed` and is not the head branch of an open pull request (`store.open_pulls()`).
5. `_is_app_only_branch(source, plan.branch)` is true: `foreign_commits` (`src/devops_cli/roadmap/stage/stage.py:1140`) is 0, so only the identity of the clone wrote to the branch past the default branch. This read is local, so a branch that a person wrote to costs no request in any round.
6. `closed_plan_status(repo, plan)` gives a `PullStatus`: the pull request has the recorded branch as its head, its state is `closed` and `merged` is false.
7. `status.head_sha == tips[plan.branch]`: the tip of the branch is the head commit of the pull request.

The rule then gives `Removal(item, plan.branch, None, tip=tips[plan.branch])`. The `tip` is the head commit of the pull request, so `_delete_rejected_branch` leases that commit. `pull=None` keeps `_remove_staged` from closing a pull request. A branch that fails one of these conditions gets no line, as a branch that `_app_only` keeps gets none.

The step writes no Status, no comment and no `stage.rejected`. `_remove_staged` clears `STAGE_REMOVAL_KEYS` (`src/devops_cli/roadmap/stores/store.py:395`), as it does for the other two delete rules, and that clearing keeps `STAGE_JOB_KEYS`, the failure ledger and `stage.size`.

### One reader of the plan pull request status

`closed_plan_status(repo: str, plan: RecordedPlan) -> PullStatus | None` goes in `src/devops_cli/roadmap/stage/stage_rejected.py` and holds the two checks that `closed_plans` makes now: `plan.is_pull(plan.pull, status.head_ref)`, and a state of `closed` with `merged` false. `closed_plans` calls it, so both paths read a pull request with one function.

### A failed read fails the item, as the rejected-plan rule does

A `DevOpsCLIError` of `get_pull_status` becomes `StageFailure` through `write_failure`, which is `_write_failure` (`src/devops_cli/roadmap/stage/stage.py:1656`) made public and added to `__all__`. The failure goes into `StagePlan.failed`, so the row prints a `failed` line, records the failure mark in the item record, and raises `raise_for_failed` (`src/devops_cli/roadmap/steps/cleanup.py:322`). `read_cleanup_round` does the same with a failed read of a rejection (`src/devops_cli/roadmap/stage/stage.py:1498`).

### One read of the open pull requests per round

`_app_only` reads `store.open_pulls()` at `src/devops_cli/roadmap/steps/cleanup.py:206`. The new rule needs the same head branches, so `run_cleanup` makes the one read and passes `drafts`, the set of head branches, to both rules. It makes no read when no branch on `origin` names an issue.

### The document table

`docs/roadmap/stage.md` gets the section "The branches that the cleanup row deletes", before "The orphan draft of a failed write". It holds one table with the columns of the rule, the item Status and what the rule deletes, and one row for each of the five rules:

| The rule | The item Status | What it deletes |
| :--- | :--- | :--- |
| A rejected plan | open, New or Ready | the plan branch of a plan pull request that a person closed with no merge |
| A closed item | closed | its recorded branch, or its other App-only branch |
| An App-only branch | closed, or open and not Ready | a branch that holds no commit past the default branch |
| An orphan | open, with an old `stage.pending` mark and no pull request; no stage Job holds the item | the branch of the mark |
| A closed plan branch of a started item | open, not New and not Ready | the recorded plan branch, when the plan pull request is closed with no merge, the head of the pull request is the tip of the branch, only the identity of the clone wrote to it, and no open pull request has it as its head |

The section states that the last rule deletes the branch only, and that it changes no Status and posts no comment.

## Rejected alternatives

- **Extend `staged_plans`** (`src/devops_cli/roadmap/stage/stage_rejected.py:205`). Its filter takes New and Ready items (`src/devops_cli/roadmap/stage/stage_rejected.py:219`), and its path writes a rejection record, posts the comment of `comment_text` and returns the item to New (`_reject_plan`, `src/devops_cli/roadmap/stage/stage.py:1709`). The issue forbids each of those writes for a started item.
- **Extend `_app_only`** (`src/devops_cli/roadmap/steps/cleanup.py:185`). It continues on an open item whose branch is not empty (`src/devops_cli/roadmap/steps/cleanup.py:213`), and a plan branch holds the plan commit, so its condition must become a second rule inside it.
- **Delete with `delete_plan_branch`** (`src/devops_cli/roadmap/stage/stage_phases.py:145`). It calls `delete_branch` (`src/devops_cli/roadmap/phases/publish.py:425`), which makes a temporary repository and pushes to `CONST_GITHUB_CLONE_URL`, not to the `origin` of the clone `source` that the row read. The round could then not tell a refused delete from a deleted one through the read of `origin` after the writes (`src/devops_cli/roadmap/steps/cleanup.py:305`), and the tests of the row, which run against a local `origin`, could not see the delete. `_delete_rejected_branch` leases the same commit in the clone.
- **A judged mark in the job record**, as the rejected-plan rule has with `stage.rejected`. A new mark needs a store write and a reader, and the branch list that the row reads already answers the question: a branch that the row deleted is not in the tips of the next round.
- **Read the pull request status each round and skip on a 404.** It sends one request per round for each judged plan.

## Risks / Trade-offs

- **The rule clears the stage plan marks of a started item** → `_remove_staged` clears `STAGE_REMOVAL_KEYS` (`src/devops_cli/roadmap/stage/stage.py:1688`). The implement job writes its own branch and pull request as `implement.branch` and `implement.pr`, and `recorded_branch` (`src/devops_cli/roadmap/implement/implement.py:233`) reads that pair first, so the implement job keeps its record.
- **A commit lands on the branch between the read and the delete** → the lease refuses the delete, the line of the branch is `refused`, the branch stays, and the record is cleared so no later round reads the pull request.
- **A pull request read fails** → the item gets a `failed` line and the round fails; the branch stays and a later round judges it again.

## Open Questions

None. The rule takes any Status other than New and Ready, which covers In Progress, In Review, Planned and Blocked open items, as the issue correction states.
