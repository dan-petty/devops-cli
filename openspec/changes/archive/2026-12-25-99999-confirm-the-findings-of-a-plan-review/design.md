# Design

## Decisions

- **Only a plan gets the two runs.** `agent_phase` calls `settled_replies` only for `PullKind.PLAN`. The code that builds the request of a reviewer does not change, so a pull request with code sends the same requests. `ReviewReply` stays as it is for the same cause: its schema is a part of the request.
- **The posted reviews stay two.** The claims of the search join the review for defects. So the markers, the labels, the fix rounds and the rule "one review for each reviewer" do not change.
- **A claim counts when it is blocking and does not hold.** The search writes in a claim what must be true for the plan to be right. Therefore the review shows it as `Does not hold: <claim> (<place>) <effect>`.
- **The confirm run gets each statement with a short id.** The ids are `s1`, `s2` and so on, over both reviews. A statement of a reviewer is one evidence note with its place, and the run also gets the reason of the reviewer, as in the trial. A reply with no evidence gives its reason as the statement. The prompt has the case of the reviewers first and then the statements.
- **The confirm run decides only needs fix.** `model_judgement` in `review.py` defines the cases:
  - `needs_fix`: the run gets each statement.
  - `discard` with evidence at a file of the diff: the verdict stands. The step only labels it, and an agent decides the close (`SECURITY.md`, Agent Steps).
  - `discard` with no such evidence: the present rule reads it as needs fix, so the run gets its statements too.
  - `issue_changed`: the verdict stands. It speaks of the issue and not of the files.
  - `mergeable`: the reply has no statement. The review for defects can still get a claim of the search.
  - When the review for defects stands as a discard or as issue changed, it also names the confirmed claims, because the next agent needs them.
- **A statement with no answer counts as confirmed.** In 3 of 60 confirm runs of the trial, one id had no answer. An answer with an unknown id counts for nothing. When an id has two answers, the answer that confirms it wins.
- **The evidence line is at a file of the plan.** `publish` keeps only evidence at a file of the diff. The place of a claim is often a living spec, which is not in the diff. So the line is at the file of the diff that the place names, or else at `tasks.md`, and its text holds the place.
- **The reason changes with the statements.** The reason of a reviewer speaks of all its statements. It stays only when all of them stay. Otherwise the reason gives the count of the statements that are blocking defects.
- **The settled reply is a model of its own.** In the trial, a claim with its place and its effect had a median of 483 characters, and at most 764. A note of a reviewer holds 300. `SettledReply` holds a note of `TEXT_CHARS` (600) characters, and `out/verdict.json` holds the replies as before.
- **A run with no reply raises.** `agent_phase` then writes the status `limit_reached` or `failed`, and `publish` writes no verdict and no label. `stopped_error` of the refine judge maps the stop to the error, so one table serves both steps.
- **The phase checks the commit before the runs.** `InvestigationTools` answers "no match" when git cannot read the commit. The confirm run would then see an empty repository and refute each statement, and the review would be mergeable. So `git cat-file -e` on the head stops the review first.
- **The budget is the budget of the trial.** Each run has 60 requests and 120 tool calls. The median search made 47 requests and 85 reads, and 16 of 70 searches used all 60 requests and still gave a reply. Refine has 20 and 30 for its judge and 100 and 150 for its investigation, which are other measurements. `roadmap.review.token_budget` also caps each run, so there is no new setting.
- **The model is the model of the reviewer of defects.** The trial used it for both runs, so the task `review_defects` gives the model, the window and the effort.
- **The labels are the labels of the step.** The runs have the row `review`, the toolset `judge`, the request type `judge` and the stage `review_defects`. The run names are `review_search` and `review_confirm`. The dashboards read the row from the labels, and the alert rules group by the row and the tool, so no reader needs a change. `out/counts.json` now also holds the tool calls of the phase.
- **The Job keeps its size.** The longest calls of the trial are 146, 407, 684 and 384 seconds, which is 1,621 seconds. `REVIEW_JOB_DEADLINE_SECONDS` is 3,300. The container `agent` keeps its limits of 4 CPU and 23Gi (`k8s/devops/runner-sizes/base/cronjob-runner.yaml`). The tools run git commands on one clone, as in refine.
- **A call without `--phase` makes no run with tools.** It has no clone. The Service always uses the phases.

## Rejected alternatives

- **Give the two reviewers read tools.** Rejected: in the trial, the present prompt with read tools found fewer blocking defects than the search with its one question.
- **The confirm run without the search.** Rejected: it stops 6 plans with a blocking defect, and with the search 13.
- **The search without the confirm run.** Rejected: 32 of 75 statements of the search were small, and a review with only small statements would use a fix round.
- **A third posted review for the search.** Rejected: `Reviewer` gives the markers and the round rules of the step, and a third review adds nothing for the fix agent.
- **One confirm run for each statement.** Rejected: the median run costs 161,000 input tokens for all statements together, and most of them are the plan and the diff.
- **A longer note in `ReplyEvidence`.** Rejected: it changes the schema in the request of a pull request with code.
- **Mergeable when the search fails.** Rejected: 1 of 71 searches of the trial ended with an error of the gateway, and that plan would pass with no check.
- **A setting for the two counts.** Rejected: the prompts name "about 60 reads", so the counts and the prompts change together.

## Open questions

- The sentence of the confirm prompt that says when a missing acceptance criterion is `blocking` came after the trial. The numbers of the confirm run are for the prompt without that sentence. The first follow-up task measures the prompt that the step uses.
