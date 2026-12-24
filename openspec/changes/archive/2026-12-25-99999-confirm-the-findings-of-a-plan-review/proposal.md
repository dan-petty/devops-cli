# Proposal: #99999

## Why

The review of a plan pull request stops good plans and passes bad plans (#99999). The step `devops roadmap step review` asks two reviewers, and each one makes one model call with no tool. The diff of a plan holds no code, so a reviewer cannot check what it says about the code. It writes an assumption as a defect, or it does not report a true defect. A false finding uses one of the 3 fix rounds, and after the third round the item is Blocked. A missed defect gets `verdict/mergeable`, and an agent then builds it.

## What Changes

- For a plan, the phase `agent` makes a search after the two reviewers. The search reads the clone at the head of the pull request with the read tools of refine. It looks for texts that stay in the repository and say the opposite after the change. Its blocking claims join the review for defects.
- When a review of a plan asks for a fix, one confirm run with the same tools gets all its statements. A review keeps needs fix only for the statements that the run confirms as blocking.
- The text of a review names the confirmed statements. The text of a review that becomes mergeable names the statements that were not confirmed.
- A run that stops, fails or goes over its budget is a failed review with no verdict.
- The requests of the review of a pull request with code do not change.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-pr-review`: a plan gets a search and a confirm run with read tools, each with a budget, and the confirm run decides needs fix.

## Impact

- Source: the new module `src/devops_cli/roadmap/steps/review_confirm.py` with two prompts, `steps/review_phases.py`, `steps/review_facts.py`, `steps/review.py`, `refine/refine_judge.py` and two constants.
- The review of a plan costs more. In the trial, the median search used 3.1 million input tokens and 375 seconds. The median confirm run used 161,000 input tokens and 84 seconds.
- The Job keeps its deadline and its container limits. The longest runs of the trial give 1,621 seconds for all four calls, and the deadline is 3,300 seconds.
- No setting, command, metric, label or marker of a review changes. The search and the confirm run count under the present labels of the step `review`.

## Feasibility

**Premise verdict:** holds

Confirmed on `origin/main` `5038f6039` and in a trial of 2026-12-24 on 34 plan heads of 19 pull requests with the present model:

- `GatewayReviewJudge.judge` in `src/devops_cli/roadmap/steps/review_judge.py` makes one `chat_structured` call with no tool. The phase `prepare` already clones the head, and `work/input.json` already holds the path in `checkout`.
- Agents that did not know the author judged each statement against the source. Of 82 statements of the two reviewers, 19 were true and blocking, 32 were true but small, and 31 were false. Of 75 statements of the search, 39 were true and blocking, 32 were small, and 4 were false.
- A confirm run kept 51 of 58 blocking statements, 19 of 64 small ones and 0 of 35 false ones.

The result for one run of each reviewer on the 34 plans:

| Review | Plans stopped | With a blocking defect | With none |
| --- | --- | --- | --- |
| The two reviewers | 23 | 7 | 16 |
| The two reviewers and the confirm run | 8 | 6 | 2 |
| The two reviewers, the search and the confirm run | 18 | 13 | 5 |

At least 27 of the 34 plans have a blocking defect, so one round of the new review still misses about half of them. The trial has too few pull requests with code for a decision on them.

## Existing Tool Considered

No open tool does this check, because it needs the plan format and the living specs of this repository. `openspec validate` checks the form of a plan and not its agreement with the code. The change uses the parts that the repository has: `investigate` and `InvestigationTools` of refine, which run on Pydantic AI, and the error map of the refine judge. Cost to build: about 270 lines of source with the reply models, two prompts and no dependency. The change deletes no code.
