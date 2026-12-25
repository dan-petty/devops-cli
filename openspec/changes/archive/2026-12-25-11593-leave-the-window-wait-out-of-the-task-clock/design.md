# Design

## Decisions

- **The windows count the wait, and the agent clock subtracts it.** The agent gets its clock as an argument already, so its limits keep their code. Two tools can wait at the same time, and their waits count one time. Without this, the clock could go backward and the agent would get more time than its limit.
- **The wait ends 55 minutes after the start, not when the agent has used a share of the time.** Near a full window, most requests wait for one or two seconds (#11266). An early end would lose a run that needs only one more short wait. The last 5 minutes hold the last request of the model and the writes of a usual run. When they take longer, the Workflow stops the pod. That also writes no stop, and the item stays due.
- **An error class of its own.** `SharedStateUnavailableError` says that the store does not answer. A full window is another state, and the log line must name it. Both have exit status 75, so the retry of the Workflow and `is_transient_fault` need no change.
