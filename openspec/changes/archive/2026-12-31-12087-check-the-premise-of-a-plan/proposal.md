# Proposal: #12087

## Why

The check of a plan in the stage Job (#12055) looks for texts that say the opposite and for callers that the plan does not name. It does not ask whether the failure of the issue can occur. A plan with a false premise loses the full delivery. The plan of #12079 (#12084) corrected a stall that no run of the Service reaches.

## What Changes

- The agent phase of the stage Job makes one more run with read tools, the premise run. It follows the input of the issue from the command or the job that starts a real run to the failure. Its reply names each step, who starts the run, and the code that makes each value that the failing code needs.
- Only the answer `no` gives the confirm run a claim. A confirmed claim goes into the one repair of the plan. The repair asks the agent for the premise verdict `false`, and `publish` then returns the item with no pull request, as it does now.
- The stage prompt permits the verdict `false` when no real run reaches the failure.
- The confirm run gets a claim with the words `This does not hold:` before it. Before, it got the claim alone. In 2 of 71 stored statements it agreed with the defect and answered `false`, because it read the claim as the statement. So a true defect was lost.
- The prompt of the confirm run tells it to judge the effect of a claim. The search is asked for claims that must be true, but 22 of the 71 stored claims name the defect. For such a claim, the words before it say the opposite of what the files show.

The issue asked for a third part in the prompt of the search. A trial showed that this is too weak: the search named a path that it did not read. A run of its own with the fields above gives the result below.

## Trial

The task model `ai.tasks.review_defects` answered for stored plans, with the repository as it was at the time.

| Case | Premise | Result of the premise run |
| :--- | :--- | :--- |
| #12084 | false | `no` in 6 of 6 runs, and the confirm run confirmed it in 3 of 3 |
| #10390 | false, because of a rule of GitHub outside this repository | `no` in 0 of 3 runs, and in 2 of 2 runs of a trial form that did not get the diff |
| #8123 | false, because no tool of the stage agent uses a setting | `no` in 0 of 3 runs |
| #10607 | false, because it reads a log line wrongly | `no` in 0 of 1 run |
| #11864 | true for a workspace that is no git checkout | `yes` in 3 of 3 runs |
| 9 other plans | true | `yes` in each of 16 runs |

- The issue calls the premise of #11864 false. That is right for a workspace that is a git checkout only: the review then lists no file of a clone. Without `.git`, it lists them, and the failure occurs. In that case the plan check found the defect that closed #11864: `devops review score` loses the matches of the findings.
- So the check finds a false premise that the code of this repository shows on the path. It misses one that needs a fact from outside, that hides in a setting that no code reads, or that comes from a log line that the issue reads wrongly. An answer `yes` is no proof.
- One premise run took 36 seconds (median) and 138 seconds at most, over 34 runs.

A second trial made 36 stored confirm runs with 71 statements again, one time for each form of the text. The stored runs had confirmed 61 statements, and the table shows the new answers for these 61. Three of the 36 runs ended with no reply in each form.

| Text for the confirm run | Confirmed | Small | `false` | No answer |
| :--- | :--- | :--- | :--- | :--- |
| The claim alone | 47 | 5 | 2 | 7 |
| `This does not hold:` before the claim | 49 | 4 | 2 | 6 |
| The effect first, then the claim | 45 | 5 | 5 | 6 |
| `This does not hold:`, and the prompt says to judge the effect | 47 | 4 | 0 | 10 |

The last form is the one of this change: it lost no true defect through the answer `false`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: the runs of the plan check, and the question of the premise run.
- `roadmap-pr-review`: the text of a claim for the confirm run.

## Impact

- New: the prompt `src/devops_cli/ai/tasks/roadmap_review_premise.md`.
- Changed: `src/devops_cli/roadmap/steps/review_confirm.py`, `src/devops_cli/roadmap/stage/stage_plan_review.py`, the prompts of the confirm run and of the stage agent, and the repair text in `messages.py`.
- No new dependency, setting, token or network access. The premise run has the model and the budget of the search.

## Feasibility

**Premise verdict:** holds
