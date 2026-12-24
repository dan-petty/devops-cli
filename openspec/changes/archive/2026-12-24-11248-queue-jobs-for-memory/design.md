# Design

## Decisions
- **One key for each of the two jobs.** Each template takes one semaphore key, so the two queues move apart. An implement Workflow and a stage Workflow can run at the same time, and two of one job cannot. This is the rule WK3 of `docs/SERVICE_PATTERNS.md`: each job has its own lane.
- **The size of the stage agent uses the peak since 2026-12-11, not the peak of 7 days.** The rule of #9828 gives 6 Gi for the 7-day peak of 3.82 GiB. A stage agent has a shell and can start the complete test suite, which gave the peak of 7.85 GiB on 2026-12-14. That peak plus 50 % is 11.8 GiB, thus 12 Gi, and the peak is 65 % of the limit.
- **A refused patch is a warning and not a failed row.** `raise_for_failed` reports the items of a round, but it also counts a failed round. After `service.max_failed_rounds` failed rounds the Service suspends the row for the whole repository, and a policy refuses the same patch in each round. The warning names the item, the Workflow and the answer of the API. It also gives the row the severity `warning` in the metrics.
- **The limit of 600 seconds stays.** A pod that no node can hold must still end. In the 7 measured days, 5 of 31 implement Workflows never started. Their `prepare` pod bound the volume of the run to a node with too little memory for `agent`. The end of the Workflow deletes that volume, and the next attempt gets a new one.

## Known limits
- A Workflow also takes the mutex of its item, which has 16 shards for each repository. A stage Workflow that needs the shard of a queued implement Workflow waits for it. This was so before this change.
- An implement pod and a stage pod fit on the largest node while it has 35.6 GiB free. From 2026-12-20 to 2026-12-23 it had 27 GiB to 34.6 GiB. With so little room, a stage pod on that node can still make an implement pod wait.
- A stage run that starts the complete suite with 2 workers can need more than 12 Gi. No stage pod did so since 2026-12-11. The class `oom` shows it.
- ADR 0049 says that `agent` admits 2 pods. The text of an accepted ADR does not change. The lanes `refine` (#4568) and `task` (#10745) also came later, with no change of the ADR.

## Rejected alternatives
- **Add the key `implement` beside the key `agent`.** Rejected: Argo documents that a Workflow at the front of the queue that needs 2 locks stops each other Workflow that needs one of them. A queued implement Workflow thus stops the stage Workflows.
- **Use a priority in the template.** Rejected: Argo reads the priority from the spec that the Service sends, and the policy admits no such key.
- **Keep `agent` at 2 and only make the stage pod smaller.** Rejected: two implement Workflows still start together, and 2 of their pods do not fit.
- **Set `agent` to 1 for the two jobs together.** Rejected: the stage job then waits for each implement run, for up to 4 hours.
- **Make the 600 seconds longer.** Rejected: the waits were up to 249 minutes, and a pod that can never start then holds the lane for the same time.
- **Add the annotation to the policy and change no lane.** Rejected: the accepted patch ends 17 of 31 Workflows of the measured week.
