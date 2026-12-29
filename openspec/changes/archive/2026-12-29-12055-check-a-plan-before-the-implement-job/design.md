# Design

## The trial

The trial ran the check on the plan heads of 37 merged Service pull requests since 2026-12-24, with the model of the task `ai.tasks.review_defects`.

| Search | Held plans (of 37) | Held plans with a real defect | Confirmed blocking statements | Median time | Longest time |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Only texts that say the opposite | 13 | 13 | 23 | 283 s | 754 s |
| The same, and callers that the plan does not name | 19 | 19 | 39 | 247 s | 499 s |

- For the first search, two agents judged each of the 23 statements against the code and the merged delivery, and did not see the answer of the confirm run. 21 were real and 2 were false. The 2 false statements were on a plan that also had 2 real ones.
- The second search held the same 13 plans and 6 more. Each of the 6 has at least one real defect in the code. One of them is the plan of #12038, whose missed callers a person had to name. The 39 statements were not judged one by one.
- No run failed.

The trial shows what the check reports, and not what it misses. All 37 pull requests merged, so the set holds no plan of a closed pull request. In the trial of #11411, one round missed about half of the plans with a true defect.

## Decisions

- **The check runs in the phase `agent` of the stage Job.** The issue proposes a finding that goes back to the stage step. In the phase, the agent that wrote the plan still has its messages and its clone, so a repair needs no second Job. The plan has no pull request before the check ends, so no implement Job can start on an unchecked plan.
- **One repair and no second check.** The judges found that 7 of 23 statements were real but not blocking. One repair keeps the cost of such a statement small, and an item cannot loop.
- **A check that fails holds nothing back.** The reviews of the pull request still come after it. The log line `The check of the plan ended` names the type of the error, so a failure stays visible.
- **`publish` gets a plan that passed the checks of the agent.** When the repair stops, or ends with no check of its edits, `publish` gets the plan that the check read. The check reads a commit that no branch names, so this plan stays in the clone. The commit holds the base and the change folder only, because `publish` drops each other edit of the agent.
- **The search has a second part for callers.** The first search did not find the missed callers of #12038, which is a case of the issue. The review of a plan pull request uses the same prompt.
- **The spend of the check has its own count.** The outcome feeds the model calls, the tokens and the model name of the stage result line, which describe the stage agent. The log line of the check holds its model calls and its cost.
- **30 minutes as the least time.** The longest check took 754 seconds, and the repair needs the rest.

## Rejected alternatives

- **A check in the sweep.** The median check is shorter than the interval of 5 minutes, and the longest is not.
- **A review of the plan pull request before the implement Job.** It adds sweep rounds and a posted review, and a repair needs a new stage Job.
- **A check of a Kilo run.** The engine `kilo` gives no messages of Pydantic AI, so the phase cannot continue its run.

## Risks

- **A false premise can still pass.** The issue also asks for a check that the premise holds in the code. This change does not do it: `prepare` checks only that cited paths and names exist, and the trial holds no plan with a false premise to measure a check. #12087 holds that part.
- **A stop in the check loses the plan.** An eviction in the added minutes ends the phase with no patch, as an eviction in the run of the agent does. The next stage Job writes the plan again.
- **The defects of a failed repair are not in the pull request.** The log holds only their count. The two reviews read the delivery.
- **A repair can make a sound part of a plan worse.** `publish` runs its own checks on the result, and the two reviews read the delivery.
- **A false statement can start a repair.** 2 of 23 were false. The task tells the agent to check each defect in the code first.
