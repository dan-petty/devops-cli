# Proposal: #11716

## Why

The `cleanup` row leaves the branch of a closed plan pull request on `origin` when the item is already started, and the alert `RoadmapIssueTwoBranches` then fires, although the text of the alert says that the row deletes such a branch (#11716). Item #11646 (closed) shows it: the plan pull request #11654 (closed with no merge) left its branch on `origin`, 12 rounds of the row sent `devops_cli_roadmap_issue_branches` with the value 2 and kept the branch, the alert fired 1 hour after the close, and the round after the merge of #11707 (closed, merged) deleted the branch with the rule for a closed item.

Three rules of the row delete a branch, and no rule takes an open item whose Status is neither New nor Ready:

- `staged_plans` (`src/devops_cli/roadmap/stage/stage_rejected.py:219`) takes open New and Ready items only. The code agrees with its spec.
- `_reconcile` (`src/devops_cli/roadmap/stage/stage.py:1148`) takes closed items only.
- `_app_only` (`src/devops_cli/roadmap/steps/cleanup.py:213`) takes the branch of an open item that is not Ready only when the branch holds no commit past the default branch. A plan branch holds the plan commit.

`docs/roadmap/stage.md` states that the row judges a closed plan pull request one time, and it names the Status of no rule in one place.

## What Changes

- The `cleanup` row deletes the recorded plan branch of an open item whose Status is neither New nor Ready, when the recorded plan pull request is closed with no merge, its head branch is the recorded branch, the tip of the branch is the head commit of that pull request, only the identity of the clone wrote to the branch past the default branch, and no open pull request has the branch as its head. The delete leases the head commit of the pull request.
- The rule deletes the branch only. It changes no Status, posts no comment of a rejected plan and writes no `stage.rejected`, because an agent works on the item.
- A commit of a person on the branch, an open pull request on the branch, the delivery of the item on the branch, and a tip that is not the head of the closed pull request each keep the branch. The record key `stage.kept_tip` holds such a tip, so a later round reads the pull request again only for another tip. A New or Ready item keeps the rejected-plan behavior of today.
- The row reads the status of a recorded plan pull request only when the recorded branch is on `origin`. A branch that the row deleted costs no request in a later round.
- `docs/roadmap/stage.md` gets a table that names the item Status of each branch-deletion rule of the row.

The result line of the row, its deletes and the branch gauge are observable, so the change carries a delta for `roadmap-stage/cleanup`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/cleanup`: the row deletes the recorded plan branch of a started item, reads a plan pull request only while its branch is on `origin`, and `docs/roadmap/stage.md` names the Status of each branch-deletion rule.

## Impact

- Code: `src/devops_cli/roadmap/steps/cleanup.py`, `src/devops_cli/roadmap/stage/stage.py`, `src/devops_cli/roadmap/stage/stage_rejected.py`.
- Documents: `docs/roadmap/stage.md`.
- Tests: `tests/roadmap/steps/test_roadmap_step_cleanup.py`, `tests/docs/test_roadmap_stage_docs_cleanup_rules.py`.
- No setting, no command, no option, no dependency. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- The three rules of the `cleanup` row read the Status sets that the issue names: `staged_plans` keeps `item.status in (CONST_ROADMAP_STATUS_NEW, CONST_ROADMAP_STATUS_READY)` after the state check (`src/devops_cli/roadmap/stage/stage_rejected.py:217`), `_reconcile` continues on `item.state is not GitHubState.CLOSED` (`src/devops_cli/roadmap/stage/stage.py:1160`), and `_app_only` takes an open item only with `item.status != CONST_ROADMAP_STATUS_READY and _is_empty(...)` (`src/devops_cli/roadmap/steps/cleanup.py:213`).
- The row already deletes a planned branch with a lease on the judged commit (`_delete_rejected_branch`, `src/devops_cli/roadmap/stage/stage.py:1693`) and clears the plan marks of the item (`_remove_staged`, `src/devops_cli/roadmap/stage/stage.py:1669`). No new write path is necessary.
- The read-only snapshot of the repository holds the items of the evidence: #11646 (closed), #11654 (closed, not merged) and #11707 (closed, merged at 2026-12-26T04:48:43Z).
- `docs/roadmap/stage.md:81` states that the row judges a closed plan pull request one time and names no Status of a rule there.

## Existing Tool Considered

The alternatives check of 2026-12-26 in the body of #11716 records the verdict `none`, and it lists its searches and their sources. The searches found only generic stale-branch actions that delete a branch by age or by a heuristic of open pull requests. None reads the recorded plan branch, the item Status, the identity of the clone or the lease. The change builds the rule in `src/devops_cli/roadmap/steps/cleanup.py` instead, at a written cost of about 1,500 tokens to build the rule and its tests, about 300 tokens a month to keep and fix it, and about 2 hours of agent time. The change deletes no internal code.
