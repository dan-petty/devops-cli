# Design

## Decisions
- **One key for each of the two jobs.** Each template takes one semaphore key, so the two queues move apart. An implement Workflow and a stage Workflow can run at the same time, and two of one job cannot. This is the rule WK3 of `docs/SERVICE_PATTERNS.md`: each job has its own lane.
- **The size of the stage agent uses the peak since 2026-12-11, not the peak of 7 days.** The rule of #9828 gives 6 Gi for the 7-day peak of 3.82 GiB. A stage agent has a shell and can start the complete test suite, which gave the peak of 7.85 GiB on 2026-12-14. That peak plus 50 % is 11.8 GiB, thus 12 Gi, and the peak is 65 % of the limit.
- **A refused patch is a warning and not a failed row.** `raise_for_failed` reports the items of a round, but it also counts a failed round. After `service.max_failed_rounds` failed rounds the Service suspends the row for the whole repository, and a policy refuses the same patch in each round. The warning names the item, the Workflow and the answer of the API. It also gives the row the severity `warning` in the metrics.
- **The limit of 600 seconds stays.** A pod that no node can hold must still end. In the 7 measured days, 5 of 31 implement Workflows never started. Their `prepare` pod bound the volume of the run to a node with too little memory for `agent`. The end of the Workflow deletes that volume, and the next attempt gets a new one.
- **The 600 seconds do not count while another roadmap job is on the node of the Workflow.** See the next section.
- **The fix-checks pod keeps 23 Gi.** See the section after it.

## A wait for another job, and a pod that can never start

The two states look the same in the pod: `Unschedulable`, with the message `Insufficient memory`. Two designs can tell them apart.

**(a) An `unschedulable` end that did no work uses no continuation.** The Workflow still ends after 10 minutes, so Expected 2 stays false. Each end deletes the volume with the work of `prepare` and writes a comment on the issue. The design is wrong for a pod that can never start: no counter goes up, so the Service starts it again for good. It needs a second counter to stop.

**(b) The 600 seconds do not count while a live stage, fix-checks, infra-apply or other implement pod is on a node that could hold this pod.** The volume of the run is on one node, so the only node that counts is the node of the earlier pods of the Workflow. The watch reads the pods of the Workflow already. It needs one more list of pods, only while a pod is unschedulable, and the Role allows that list. The design is wrong in two states. A pod that can never start waits longer when a stage pod runs on its small node. A pod that waits for a pod of a different kind, such as a docs-audit pod, ends after 10 minutes.

**Decision: (b).** It makes Expected 2 true, and it needs no new record, setting or annotation. Each round of the wait uses the code of a progress. It keeps the time in the annotation `progress-at` and moves the deadline, so the 600 seconds count from the last such round. Without that time, a round in the seconds between the end of the other pod and the placement of this pod ends the Workflow. The time helps when the last round of the wait is at most 600 seconds old. When the rounds are further apart, a round in these seconds still ends the Workflow, and the next round continues it with one of the 4 continuations.

**The bound.** The wait counts as progress up to `roadmap.implement.deadline_stall_seconds` (8400 in the cluster). So a try of a pod that can never start ends after at most 2 hours and 45 minutes. `continuations_per_item` (4) allows 5 tries, and then the item is Blocked.

**Proof on the measured data.** In the 8 days to 2026-12-24 08:30 UTC, 13 `agent` pods waited for more than 10 minutes and then started. The longest wait was 45 minutes. A stage, fix-checks or implement pod was on their node in 56 of 59 samples of 5 minutes. Five `agent` pods never started. No stage or fix-checks pod was on their node in any sample.

The sizes of the nodes do not help. Three nodes can allocate 58 GiB each, but the other pods of two of them leave about 18 GiB. The Role of the Service lists the pods of one namespace only, so the watch cannot calculate the free memory of a node.

## The size of the fix-checks pod

The rule of the stage pod would give 9 Gi: the peak since 2026-12-11 is 5,892 MiB over 33 pods. The evidence does not support that size.

- The pod with the peak of 14,572 MiB ran on 2026-12-06 from 06:55 UTC. Its memory went up for 25 minutes while the container used 3.9 of its 4 CPUs. This is the form of a complete test run. The log of the pod is gone, so the command is not known.
- That Job had `PYTEST_XDIST_AUTO_NUM_WORKERS` 4 already. #9223 set the variable for the stage pod only, so it did not remove the cause here.
- The implement agent runs the same shell with the same 4 workers. It reached 16,448 MiB and 16,804 MiB in 2 runs on 2026-12-18.

A fix-checks pod with 9 Gi can thus be killed for its memory, and the next attempt has the same size. The size stays, and rule (b) covers the wait for such a pod.

## Known limits
- A Workflow also takes the mutex of its item, which has 16 shards for each repository. A stage Workflow that needs the shard of a queued implement Workflow waits for it. This was so before this change.
- An implement pod and a stage pod fit on the largest node while it has 35.6 GiB free. From 2026-12-19 04:00 UTC to 2026-12-23 16:00 UTC it had 28.2 GiB to 34.7 GiB. With so little room, a stage pod on that node still makes an implement pod wait. The Workflow then does not end.
- A wait of more than the stall time ends the Workflow and uses a continuation. The longest measured wait is one third of that time.
- A Workflow that waited has less time for its work, because the ceiling of 4 hours counts from the start of the Workflow.
- A Workflow whose `prepare` pod went to a node that is too small ends after 10 minutes and uses a continuation, also when the largest node was full at that time.
- A stage run that starts the complete suite with 2 workers can need more than 12 Gi. No stage pod did so since 2026-12-11. The class `oom` shows it.
- ADR 0049 says that `agent` admits 2 pods. The text of an accepted ADR does not change, so a dated line in its Status History gives the new fact.

## Rejected alternatives
- **Add the key `implement` beside the key `agent`.** Rejected: Argo documents that a Workflow at the front of the queue that needs 2 locks stops each other Workflow that needs one of them. A queued implement Workflow thus stops the stage Workflows.
- **Use a priority in the template.** Rejected: Argo reads the priority from the spec that the Service sends, and the policy admits no such key.
- **Keep `agent` at 2 and only make the stage pod smaller.** Rejected: two implement Workflows still start together, and 2 of their pods do not fit.
- **Set `agent` to 1 for the two jobs together.** Rejected: the stage job then waits for each implement run, for up to 4 hours.
- **Make the 600 seconds longer.** Rejected: a pod that can never start then holds the lane for the same time in each case.
- **Skip the 600 seconds while a roadmap job runs on any node.** Rejected: while the 5 pods that never started waited, such a pod was on the largest node in 108 of 186 samples of 5 minutes. So they would hold the lane longer for a pod whose end gives them nothing.
- **Add the annotation to the policy and change no lane.** Rejected: the accepted patch ends 17 of 31 Workflows of the measured week.
