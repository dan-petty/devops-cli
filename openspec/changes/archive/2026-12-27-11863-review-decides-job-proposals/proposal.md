# Proposal: #11863

## Why

A stage run and an implement run can propose a lesson and flag an entry as wrong (#9695). Each proposal waits in the pending hash of the jobs for 7 days, and no code decides it (#11863). So no lesson of a job becomes an entry, and a flag changes nothing.

## What Changes

- The daily review gets the class `topic`: the lessons of one topic key, when the runs of 2 items or more sent them. Code reads the files that the lessons name at the head commit, as for the classes `conflict` and `due`, and the model gets no tool.
- The model says if the lessons are the same one and if a file proves it. Code then sends one `add` of the curator with the text of one lesson. The links of the entry name the files and the runs that agree. Each other answer refuses the lessons.
- An approved entry with `wrong` flags of 2 items or more joins the class `due`, with its request and its verdicts. A flag of a run also reaches an entry of the owner scope.
- Items count, and not runs. A second attempt is a run of its own, and it reads the same text.
- After a verdict, the judged runs go out of the pending record in one transaction. A run that came during the call stays.
- `propose` reads the record of a topic again in the transaction of its write. Before, a run could lose its text to another run, or to the review.
- A variant keeps the title of its run, and names the runs whose text had no place.
- The classes come in the order `approval`, `conflict`, `due`, `topic`, `pair`, so a topic with no valid reply takes nothing from an approval or a claim. Of the 50 slots, 25 are for approvals and 5 for topics. The 100 requests to GitHub of a run are 20 for conflicts, 60 for due entries and 20 for topics.
- The entropy rule of the gate reads only the slug in the link of a run. The names of many runs looked like a secret, and the gate refused the entry.
- A verdict that the store refuses counts as `none` in the log and in the counter.
- An approval and a pair get no verdict when the text or a link of an entry changed after the review read it. Since #11742 only the claims had this check, so a verdict could reach a title that the model did not read.

## Capabilities

### New Capabilities

- `project-brain/job-review`: when the proposals of jobs become a case, what a verdict needs, the new entry, and what goes out of the store.

### Modified Capabilities

- `project-brain/review`: the class `topic`, the flagged entries, the reasons, the requests to GitHub, a change during the call, and the log.
- `project-brain/gate`: the link of a run in the entropy rule.
- `project-brain/proposals`: what the record of a topic holds, and the write of a run beside another writer.
- `metric-instruments`: the pairs of the counter `devops_cli_brain_review_total`.

## Impact

`roadmap.brain.mode` stays `plan`, so the merge changes no entry and no pending record. From the first run after the release, the lessons of jobs go to the model of `ai.tasks.brain_review` with the text of the files that they name, by default the hosted group `deepseek-v4.1-flash-1214`. They can come from a private repository. SECURITY.md rule 13 says so, and its two switches hold for them too. The cap of 0.10 USD a day and the 50 cases of a run do not change.

A new entry waits for its approval, and the repair step writes the job digest before the review. So a lesson reaches a digest two daily runs after its topic at the earliest. In mode `plan` the pending records stay, so the review judges a topic each day until its 7 days end.

Fits one pull request: yes.

## Feasibility

**Premise verdict:** holds, with two details that the issue does not name.

At the base commit, `_ACCEPTED_ORIGINS` of `brain_proposals.py` names the workstation and the curator only, and the one reader of the pending hash of the jobs is `brain_state_metrics.py`. `Caller.run` holds the name of the run, and no field holds its item. The names come from `RepoRef.unit_name` and `RepoRef.adhoc_name`, which put the item before the hash and never cut it, so the item can be read from the name. `source_links` keeps typed links only, so the name of a run needs a link kind of its own.

The user `brain` of the store holds `~roadmap:v1:brain-*`, so the review can write the pending hash of the jobs. The recorded exchanges of the user `sweep` hold no join of a topic, and they stay as they are.

## Existing Tool Considered

The change uses what the repository has: the evidence reader and the limits of #11742, `chat_structured` with its schema returns, the `WATCH` of the writer, and the accept step. It deletes the unchecked write of `_job_topic`. No library decides if the lessons of a pending queue agree, and an agent framework would put a tool beside the key of the App, which ADR 0061 forbids. The change adds no dependency.
