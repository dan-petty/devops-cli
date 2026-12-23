# Design

## Decisions
- **One writer for each file.** Two sweeps of one repository can run at the same time: a scheduled one for all repositories and one of a webhook. The sweep lock of the repository lets one of them read and write the file. `concurrencyPolicy: Forbid` lets one metrics run work at a time.
- **A lost lock loses no change.** A write replaces the whole file with a rename, and each file holds the watermark of its own records. When an older copy replaces a newer one, the next run reads the changes after the older watermark.
- **The first read runs under the lock.** The store reads its listing at the first call of a step, so the store can open before the lock.
- **The sweep looks for the items that left.** The read of the changes does not show a deleted or transferred issue. Some rows only submit a unit for an item, and send no request of it. So the check at the start of a sweep compares the held open items with the open issues of GitHub. It reads each item that is not there by its number. This costs one request for each 100 open issues and pull requests.
- **A drop writes the file.** GitHub does not list an issue that left the repository. In a pod, only the file carries the drop to the next run.

## Limits
- The metrics job does not look for the items that left. Its gauges can count such an item until the next full read, 24 hours at most.
- An open issue with no Priority that left stays in the sweep file until the next full read. It is no item, so no row submits a unit for it.

## Rejected alternatives
- **Use one file for the two jobs.** Rejected: the sweep lock does not cover the metrics job.
- **Give the metrics job the sweep lock.** Rejected: a long metrics run then stops the sweeps.
- **Leave out each held item that the open listing does not give, with no read by number.** Rejected: GitHub pages the listing by offset. An issue that closes during the read can move another open issue out of the pages.
- **Increase the time limit or the request budget.** Rejected: that hides the cost of the full reads.
