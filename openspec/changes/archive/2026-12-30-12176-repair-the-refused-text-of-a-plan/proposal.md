# Proposal: #12176

## Why

`publish` refuses a plan for a missing line of its text after the agent phase has ended. The item then waits for one hour and starts again from zero. The repair of the agent phase gets only the defects of the model reviewer, so the agent never sees the finding in the run that can correct it.

## What Changes

- The agent phase runs the text checks of `publish` that need no request: the search for a secret, the verdict line, the samples of outside output and the cause of an alert.
- The one repair of the agent phase gets these findings together with the defects of the reviewer.
- `publish` keeps all of its checks.

## Capabilities

### Modified Capabilities

- `roadmap-stage/phases`: the repair of the agent phase also gets the findings of the text.

## Impact

`src/devops_cli/roadmap/stage/stage_job_phases.py`, `stage_plan_checks.py`, `stage_plan_review.py`, `src/devops_cli/lang/en/messages.py`, `docs/roadmap/stage.md` and the tests of the plan review. The change fits one pull request.

## Feasibility

- The stage Job of #12161 ended on 2026-12-30 at 13:54 UTC with the class `plan_defect` on attempt 2. The record names the missing verdict line. The run took 519 seconds, 26 model calls and 899783 tokens.
- The next run of #12161 ended on 2026-12-30 at 15:03 UTC with the same class. The record names an example URL with a password in `design.md`.
- `find_secret`, `verdict_findings`, `sample_findings` and `cause_findings` read only the files of the plan and the text of the item. The agent phase holds both.

**Premise verdict:** holds

## Existing Tool Considered

The change calls the checks and the repair that the repository has. It adds no tool.
