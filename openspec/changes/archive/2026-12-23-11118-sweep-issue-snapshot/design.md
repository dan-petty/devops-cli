# Design

## Decisions
- **One writer for each file.** Two sweeps of one repository can run at the same time: a scheduled one for all repositories and one of a webhook. The sweep lock of the repository lets one of them read and write the file. `concurrencyPolicy: Forbid` lets one metrics run work at a time.
- **A lost lock loses no change.** A write replaces the whole file with a rename, and each file holds the watermark of its own records. When an older copy replaces a newer one, the next run reads the changes after the older watermark.
- **The first read runs under the lock.** The store reads its listing at the first call of a step, so the store can open before the lock.
- **A drop writes the file.** GitHub does not list an issue that left the repository. In a pod, only the file carries the drop to the next run.

## Limits
- An issue that a person transfers or deletes stays in the file until a job reads it by its number, or until the next full read, 24 hours at most. A write to such an issue fails and drops it.

## Rejected alternatives
- **Use one file for the two jobs.** Rejected: the sweep lock does not cover the metrics job.
- **Give the metrics job the sweep lock.** Rejected: a long metrics run then stops the sweeps.
- **Increase the time limit or the request budget.** Rejected: that hides the cost of the full reads.
