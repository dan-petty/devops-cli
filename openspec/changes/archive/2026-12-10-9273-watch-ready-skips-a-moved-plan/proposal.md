# Proposal: the watch row skips a plan pull that moved or merged

## Why
Issue #9273. The watch row fails its full round when a bot plan pull request merges, or gets a new head, between the read at the start of the round and `gh pr ready`. `_ready_plan` (`roadmap/watch_row.py`) gives the head of the round read to `mark_ready`, and does not compare it with the fresh status that `read_ready_draft` reads. `_check_head` (`roadmap/steps/ready.py`) raises a plain `RoadmapImplementError` on a moved head, and a merged pull keeps its head, so `gh pr ready` then fails on the closed pull. The error leaves `watch_round`, so the later pulls of the round, `_check_closed_stage_plans`, `run_fix_checks_round` and `run_fix_conflict_round` do not run. `_apply_ready_step` also sends each open plan pull that is already ready to `_ready_plan` again in each round, which makes the race window larger. From 2026-11-16 to 2026-12-09, Loki holds 22 head-moved lines and 31 closed-pull lines of this path.

## What Changes
- `_apply_ready_step` sends a plan pull to `_ready_plan` only when the round read gives a draft, as the delivery branch does.
- `_ready_plan` reads the fresh status of the pull once, compares it with the head of the round, and then gives it to `read_ready_draft`. When the pull is not an open draft, or its head is not the head of the round, the row logs the skip at INFO, sends no `gh pr ready` and goes on with the next pull. It does not keep the head in `ready_head`, so the next round judges the new head.
- `_check_head` raises `HeadMovedError` on a moved head. `_ready_plan` and `_draft_bot_pull` catch it, log the skip at INFO and go on. `HeadMovedError` is a subclass of `RoadmapImplementError`, so `mark_ready`, `mark_draft` and `devops roadmap step ready` still raise on a moved head for every other caller.
- The docstring of `HeadMovedError` names the new site, and `docs/ERRORS.md` is generated again.
- The spec `roadmap-watch-row` gets a requirement for the skip. This is behavior that the Service shows in its logs and its round result, so the change has a delta.

## Capabilities
- Modified: `roadmap-watch-row` (one ADDED requirement).

## Impact
A plan pull that moves or merges during a round no longer fails the round, and the Service no longer logs `Service job execution failed ... watch: PR #<n> head moved` or `... gh pr ready failed` for it. The row no longer runs `gh pr ready` on a plan pull that is already ready. `_check_closed_stage_plans` still records `stage.ready` for a plan pull that is not an open draft.

## Acceptance criteria
The acceptance criteria of #9273, word for word:

- A test of `watch_round` proves that a plan pull that is a draft in the round read (`isDraft: true`), with a head that moved before the mark, gives no error. The row runs no `gh pr ready`, it processes the next pull of the same round, and it runs `run_fix_checks_round`.
- A test proves the same result for a plan pull that is a draft in the round read and that merged before the mark (`state: closed`, `merged: true`).
- A test proves that `_apply_ready_step` runs no `read_ready_draft` and no `gh pr ready` for a plan pull that is not a draft.
- Tests prove that `mark_draft` and `devops roadmap step ready` still raise an error on a moved head.
- Live check: 7 d after the image with the fix runs in `roadmap-service`, this LogQL query gives 0 or no result. On 2026-12-09 it gives 22 for the 7 d before 22:06Z.

```logql
sum(count_over_time({namespace="devops", service_name="roadmap-service"} |~ "head moved: current|Only draft pull requests can be marked" [7d]))
```

## Feasibility
- The causes were read at origin/main 69f7238d3: `_ready_plan` calls `mark_ready(..., expected_head=head)` with no compare of `draft.pull`; `_check_head` raises a plain `RoadmapImplementError`; `_process_graphql_nodes` catches only `GitHubNotAnIssueError`; `_apply_ready_step` checks `is_draft` only for a delivery.
- `PullStatus.is_open_draft` (`github/client.py`) and `HeadMovedError` (`exceptions/roadmap.py`) exist. `Draft.pull` is the fresh `PullStatus` of `read_draft`.
- The issue gives the Loki counts and the trace of homelab#1166 (2026-12-09T19:24Z) that show the race.

## Existing Tool Considered
No open tool covers the ready path of this row: it is the routing logic of the project. The change reuses the existing `HeadMovedError` and `PullStatus.is_open_draft`, and deletes no internal code. The written cost to build: about 25,000 tokens and 1 hour.

This change fits one pull request.
