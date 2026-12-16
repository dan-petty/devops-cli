# Proposal: #10317

## Why

A plan can build on work that did not merge, or can call a closed issue the open tracker (#10317). The stage job and its checks accept such a plan, and a reviewer found both faults by hand.

## What Changes

- `publish` of the stage job reads the state of each issue and pull request that the plan cites, once for each number.
- It refuses a plan that cites a pull request closed with no merge, or an issue closed as not planned or as a duplicate, with no statement that it is closed.
- It refuses a plan that calls a closed issue the tracker of work with no statement that it is closed.
- The stage prompt tells the writer to cite the open item.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: the check of the cited work, and the list of the checks of a plan.

## Impact

- `src/devops_cli/roadmap/stage/stage_plan_checks.py` and `stage_job_phases.py`, `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, `src/devops_cli/lang/en/messages.py`.
- One GitHub read in `publish` for each cited number. A failed read is `ci_infra`.
- No dependency, setting, command or manifest.

This change fits one pull request.

## Feasibility

- The premise is confirmed. `devops gh issue view 10053 --json state,stateReason` gives `CLOSED` and `NOT_PLANNED`. `devops gh pr view 10224 --json state,mergedAt` gives `CLOSED` with no merge time. #10043 is `CLOSED` as completed.
- The fixtures are lines of the first heads of plan pull requests #10288 and #10290. The tests fail on the base: each plan is staged.

## Existing Tool Considered

No open tool reads the citations of an OpenSpec change. The check uses `GitHubClient.get_issue` and the reference expression of the GitHub snapshot of the job. Cost to build: about 30,000 tokens and 1 hour. No internal code is deleted.
