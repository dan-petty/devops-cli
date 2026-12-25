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
- **A statement with no answer counts as confirmed.** In 9 of 180 confirm runs of the trial, 15 ids had no answer. So the run gets one more turn that names the missing ids, and then its reply passes as it is. The answers of both turns count, because the second reply can hold only the missing ones. An answer with an unknown id counts for nothing. When an id has two answers, the answer that confirms it wins.
- **The evidence line is at a file of the plan.** `publish` keeps only evidence at a file of the diff. The place of a claim is often a living spec, which is not in the diff. So the line is at the file of the diff that the place names, or else at `tasks.md`, and its text holds the place.
- **The reason changes with the statements.** The reason of a reviewer can hold the defect that its evidence only names. So it stays with one of the statements of the reviewer, and the count in front of it says when a statement is gone. When only claims of the search stay, the reason gives the count and names the search.
- **A review holds 10 lines.** A claim keeps its effect, because the fix agent needs it: a note that is too long loses the end of its place and then of its claim. In the trial, 11 of 75 claims were longer than one line can hold. When a discard stands, its lines leave at least 5 lines for the confirmed claims, and a line at a file of the diff comes first, because `publish` needs one.
- **The settled reply is a model of its own.** In the trial, a claim with its place and its effect had a median of 483 characters, and at most 764. A note of a reviewer holds 300. `SettledReply` holds a note of `TEXT_CHARS` (600) characters, and `out/verdict.json` holds the replies as before.
- **A run with no reply raises.** `agent_phase` then writes the status `limit_reached` or `failed`, and `publish` writes no verdict and no label. `stopped_error` of the refine judge maps the stop to the error, so one table serves both steps.
- **The phase checks the commit before the runs.** `InvestigationTools` answers "no match" when git cannot read the commit. The confirm run would then see an empty repository and refute each statement, and the review would be mergeable. So `git cat-file -e` on the head stops the review first.
- **The budget is the budget of the trial.** Each run has 60 requests and 120 tool calls. The median search made 47 requests and 85 reads, and 16 of 70 searches used all 60 requests and still gave a reply. Refine has 20 and 30 for its judge and 100 and 150 for its investigation, which are other measurements. `roadmap.review.token_budget` also caps each run, so there is no new setting.
- **The model is the model of the reviewer of defects.** The trial used it for both runs, so the task `review_defects` gives the model, the window and the effort.
- **The labels are the labels of the step.** The runs have the row `review`, the toolset `judge`, the request type `judge` and the stage `review_defects`. The run names are `review_search` and `review_confirm`. The dashboards read the row from the labels, and the alert rules group by the row and the tool, so no reader needs a change. `out/counts.json` now also holds the tool calls of the phase.
- **The Job keeps its deadline.** The longest calls of the trial are 146, 407, 684 and 384 seconds, which is 1,621 seconds. `REVIEW_JOB_DEADLINE_SECONDS` is 3,300.
- **The Job gets 1Gi of memory.** The container `agent` had the size of the fix-conflict Job, 1 CPU and 512Mi. A run of this step on 28 plan heads with the real model used at most 359 MiB of anonymous memory and 722 MiB of resident memory. The second number is the sum over the processes, so it counts a page that two git processes share twice. The refine pods use the same read tools, and 378 of 379 pods in 7 days stayed below 1Gi (the 99th percentile is 850 MiB). The infra-plan Job has 1 CPU and 1Gi, so the review uses that template, and the admission policy admits the size already. A run that the kernel kills has no verdict, and the watch row starts the next review.
- **A call without `--phase` makes no run with tools.** It has no clone. The Service always uses the phases.

## Rejected alternatives

- **Give the two reviewers read tools.** Rejected: in the trial, the present prompt with read tools found fewer blocking defects than the search with its one question.
- **The confirm run without the search.** Rejected: in the three confirm runs it stopped 3 to 6 plans with a true cause, and with the search 11 to 13.
- **The search without the confirm run.** Rejected: 32 of 75 statements of the search were small, and a review with only small statements would use a fix round.
- **A third posted review for the search.** Rejected: `Reviewer` gives the markers and the round rules of the step, and a third review adds nothing for the fix agent.
- **One confirm run for each statement.** Rejected: the median run costs 165,000 input tokens for all statements together, and most of them are the plan and the diff.
- **A longer note in `ReplyEvidence`.** Rejected: it changes the schema in the request of a pull request with code.
- **A template of its own with 2Gi.** Rejected: it needs a new manifest, a new name in the Role and a wider admission policy, and the measured reviews stay below 1Gi.
- **Mergeable when the search fails.** Rejected: 1 of 71 searches of the trial ended with an error of the gateway, and that plan would pass with no check.
- **A setting for the two counts.** Rejected: the prompts name "about 60 reads", so the counts and the prompts change together.
