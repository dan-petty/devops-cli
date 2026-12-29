# Proposal: #12055

## Why

A plan goes to the implement Job with no review. The watch row holds the reviews back until the delivery is on the plan draft, so a defect of the plan becomes a defect of the code. Of 26 merged Service pull requests of 2026-12-26 to 2026-12-28 that started with a plan commit, none got a review of the plan.

A correction of a plan costs one more run of the stage agent. The same correction after the implement Job costs a Job with a median of 21 minutes, a run of the checks, two reviews and a fix round.

## What Changes

- After the stage agent ends, the phase `agent` of the stage Job runs the search and the confirm run of `review_confirm.py` on the plan.
- When the confirm run confirms a blocking defect, the same agent gets the defects one time and repairs the plan. No second check follows.
- A check that fails, and a repair that fails, hold no plan back.
- The search also looks for each caller that breaks and that the plan does not name.
- The two reviews of the pull request do not change. The check posts no review.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: two added requirements, one for the check with its one repair and one for a check that fails.
- `roadmap-pr-review`: one modified requirement, because the search now also looks for callers.

## Impact

Affected code: the new module `src/devops_cli/roadmap/stage/stage_plan_review.py`, `src/devops_cli/roadmap/stage/stage_job_phases.py`, the prompt `src/devops_cli/ai/tasks/roadmap_review_search.md`, one constant and two messages. No new setting, dependency, credential, egress or manifest.

The check adds about 4 minutes to a stage Job at the median and about 8 minutes at the maximum of the trial. A repair adds one more run of the agent. The check needs 30 minutes of the budget of 150 minutes, else the phase makes no check.

## Feasibility

**Premise verdict:** holds

- `_delivers_on_plan` in `src/devops_cli/roadmap/watch_row.py` holds the reviews back until the delivery is on the plan draft.
- The phase `agent` of the stage Job holds the clone, the model key and the plan, so the check needs no new container and no GitHub credential.
- The trial of the design ran the check on 37 stored plans.

## Existing Tool Considered

The change adds no tool. It calls `settled_replies` of `review_confirm.py`, which runs on Pydantic AI, and gives the repair to the stock `Coder` agent of pydantic-ai-harness that wrote the plan. `openspec validate` checks the form of a plan and not its statements about the code. An external review tool needs a pull request and does not know the plan format. The change costs about 7,000 tokens of code, prompts and tests. It deletes no internal code.
