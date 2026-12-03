# Proposal: #5501

## Why

The stage eval cannot compare two planner inputs. A guide comment in a scaffolded plan file never reaches the planner, because the render of the change folder writes each file from the structured reply. E1 of the pipeline split design (#5482) tests the guide text where the planner reads it: as input text. The A/A run, the A/B run and the live trial need this switch, and they stay in #8018, #8019 and #8020.

## What Changes

- `devops roadmap eval stage` gains `--arm A|B` (default A) and `--guide <path>`. Arm B adds the text of `docs/roadmap/stage-guide.md` to the instructions of each plan call. Arm A is the input of the job.
- `docs/roadmap/stage-guide.md` holds the guide text: one section for `proposal.md`, `tasks.md`, `design.md` and the spec delta. It does not depend on a golden case.
- Each result row of the stored report names its arm, the gate problems of its first reply and the plan check problems of its first reply. A row with no arm reads as arm A.
- The form `arms <report> ...` pairs the cases of the two arms and prints the exact McNemar p and the lift of arm B. A first reply passes when no gate and no plan check rule finds a problem.
- `scipy` becomes a direct dependency. It was a locked dependency of `statsmodels` already.
- The title and body rules of the plan check stay out of the pass measure, because they need the pull request. The rules of the files of the change folder count.
- The model runs, the live trial and the decision rule stay in #8018, #8019 and #8020.

## Capabilities

`roadmap-stage-eval`.

## Impact

- The eval stage command gains two options and one form. A run with no new option behaves as before, and its report rows gain three keys.
- No live planner code changes. The guide client wraps only the eval planner client.
- No model call runs in this change.

## Feasibility

- The `eval stage` command has no `--arm` option, and `docs/roadmap/stage-guide.md` does not exist on `origin/main` before this change.
- `StageProposal` calls reach `chat_structured` with the instructions as the first argument, so a client wrapper adds the guide without a change of `plan_item` or `render_change`. The request text stays a JSON object, so its cache break stays where the planner puts it.
- scipy 1.18.1 is in `uv.lock` and installed. `binomtest(4, 16, 0.5).pvalue` is 0.0768 to four places, which is the exact McNemar p for 12 and 4 discordant pairs.
- The issue body names the A/A and A/B comments as criteria. The refine block of the issue moved them to #8018, #8019 and #8020, so this change delivers the code part only.

## Existing Tool Considered

`scipy.stats.binomtest` gives the exact McNemar p, and `pydantic-evals` stays the harness that the golden set uses. The project code is the arm switch, the guide client and the pairing: about 200 lines, 150k tokens and half a day.
