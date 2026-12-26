# Proposal: #11723

## Why

Each entry that the accept step writes waits for a review (`review_state` is `pending_review`), and no code judges it. So no job digest and no public page can ever show an entry. The consolidate step picks 5 pairs of near entries each day and writes their ids to a log that the pod does not keep. Decision 4.3 of #9643 puts an agentic review into `brain-daily`. #11728 built the writer that applies a verdict, and nothing sends one yet.

## What Changes

- A new task `review` runs one time at the end of `devops roadmap brain daily`, over all scopes. It judges the entries that wait for approval and the pairs of the consolidate step.
- Each verdict is a curator proposal, which the accept step gives to the one writer in mode `on`. Mode `plan`, the default, writes the verdicts to the run log only.
- One spend cap (`roadmap.brain.daily_cap_usd`) holds all model calls of the daily run, in mode `plan` and in mode `on`.
- The consolidate step gives its pairs to the review in mode `plan` too, takes only entries that the review can judge, and leaves out a pair by its own label and not by the label of another pair.
- The log lines of `devops_cli.roadmap.brain` reach the container log. Until now no `brain_accept` line reached it.
- New counter `devops_cli_brain_review_total{class,verdict}`, and an absent rule of `BrainTaskLate` for the task `review`.

## Capabilities

### New Capabilities

- `project-brain/review`: the cases, the rubrics, the verdicts, the limits and the log of the review.

### Modified Capabilities

- `project-brain/upkeep`: the order of the daily run, its one ceiling, and the pairs of the consolidate step.
- `metric-instruments`: the pairs of the new task and the new counter.
- `product-monitoring-content`: the absent rule for the sixth task.

## Impact

The merge changes no entry, because `roadmap.brain.mode` stays `plan`. The daily run then pays for model calls: at most 50 cases and at most 0.10 USD a day. From the first run after the release, the texts of the entries, the private ones too, go to the model of the task `brain_review`: by default the hosted group `deepseek-v4.1-flash-1214`, as for `review`. SECURITY.md rule 13 allows that for project text, and a person merges the change that starts it, which is this one.

The second part of the review is #11742: topic groups of job lessons, entries that are due or that two job runs marked wrong, and open conflicts. These cases need files of the repository or the pending feedback of jobs. The slots of these classes are in the table already, and the next class uses them until then.

## Feasibility

At the base commit, `write_entries` applies the verdicts `approve`, `publish`, `refuse`, `supersede`, `distinct` and `conflict` of the curator (#11728), and no code in `src/` calls `propose` with one of them. `run_consolidate` has the seam `review_fn`, whose default logs the pair ids. The ACL user `brain` holds `~roadmap:v1:brain-*`, and the pod reaches the gateway with the key of the Secret `devops-jobs-llm-key`, because the consolidate judge uses both.

## Existing Tool Considered

The review uses what the repository has: `chat_structured` of the model client (Pydantic AI, with schema checks and returns), the severity and the rubric form of the stage and refine reviews, `SpendCap` with `observe_llm_calls`, the price registry, `is_timeout` of the consolidate judge, and the accept step with its writer. `pydantic-evals` with `LLMJudge` scores the output of a task against a rubric for a report, and does not bind a verdict to an entry, a quote and a rev, so the checks here would stay. The review adds no dependency.
