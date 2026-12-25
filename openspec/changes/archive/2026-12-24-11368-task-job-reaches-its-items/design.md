# Design

## Decisions

- **The due check takes New items.** Refine sets `status/ready` after a proposal, and a task item gets none. A Priority from intake and a trusted author are enough for a run that only reads.
- **The author check is the security control.** `status/ready` came from a person or from refine, so it stood for trust. The check now calls `is_trusted` for each item, as the other jobs do.
- **The record holds the hash of the text that the run read.** An edit during the run makes the item due again. The hash leaves out the update section of the task job, so the job never makes its own item due.
- **Each run has an id of its own in its comments and issues.** The publish tries a write again in the same process, with the same reply and the same id, so a write that landed is not made again. A later run has another reply and another id. A count of runs in the job record is no replacement: the record is in the body, and an edit of a person can drop it.
- **The code holds the model of the task.** `ai.tasks` refuses a key that it does not know, so a pod of an earlier release cannot read a ConfigMap with the key `ai.tasks.task`. The tasks of the review job have the same rule.
- **A task item that the job filed waits for Ready.** Without this rule, one task could start a chain of tasks with no end.
- **The row runs second in a sweep.** On 2026-12-24, 44 sweeps of one repository ended at their deadline, and the rows at the end of the table then got no turn. The row reads the open items and submits, so it costs no other row its time.
- **The model reads the text of trusted accounts only.** The reply becomes writes, and any account can comment on a public repository.
- **The time limit leaves the time of one model request.** The run checks its time before a request, so the last request can use its whole timeout after the limit.
- **The wait of a failed Workflow is 24 hours.** Exit code 75 already gives 3 retries for a transient fault, so a Workflow that failed has a defect that a retry after 5 minutes repeats.

## Rejected alternatives

- **Intake sets `status/ready` on a task item.** Ready means that a proposal exists, and the filters of the stage and implement jobs read it.
- **A larger token budget.** The total grows with the square of the number of requests, so a larger limit moves the fault to the next longer run.
- **The Qdrant key of the refine pod.** The key can write the research index, and the agent only reads.
