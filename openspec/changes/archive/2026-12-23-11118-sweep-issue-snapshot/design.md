# Design

## Decisions
- **The listing corrects itself in one place.** The rows, the item read model, the gauges and the sub-issue counts all use the listing. So the listing finds an issue that left, and no job has a check of its own.
- **The open issues come first, and the changes second.** An issue that closes, opens or reopens between the two reads is in the second read, whose record wins. In the other order, an issue that closes between the reads is in neither one and looks like an issue that left.
- **The read of the open issues is the truth for open parents.** GitHub does not move the `updated_at` of a parent when a sub-issue leaves. The open read gives the count of each open parent at that time. So the listing is merged two times: first to its state at the open read, and then with the later changes. A changed issue that is closed and not in the open read closed before it, so its close does not move the count again.
- **One writer for each file.** Two sweeps of one repository can run at the same time: a scheduled one for all repositories and one of a webhook. The sweep lock of the repository lets one of them read and write the file. `concurrencyPolicy: Forbid` lets one metrics run work at a time.
- **A lost lock loses no change.** A write replaces the whole file with a rename, and each file holds the watermark of its own records. When an older copy replaces a newer one, the next run reads the changes after the older watermark.

## Races and failures
- **An issue leaves between the two reads.** It can stay for that run. The next run takes it out.
- **A closed sub-issue joins or leaves an open parent between the two reads.** The records do not show if this came before the open read, so the count stays as that read gave it. The number of open sub-issues is correct, and the next run corrects the total.
- **A sub-issue closes before the open read and reopens before the second read.** The count of completed sub-issues can be one too high for that run. The next run corrects it.
- **An issue changes during the read of the changes.** It can miss both reads, for example when it closed before and gets a comment then. The run leaves it out. The next run reads it again, because the watermark is not later than the start of the read, less 60 s.
- **GitHub gives a close late.** The run leaves the issue out. The overlap of 60 s brings it back in the next run.
- **A page border moves.** It cannot: the cursor of GitHub names the last entry of a page by its time and its id.
- **A page fails.** The read raises before the listing keeps anything, so the snapshot and its watermark stay.

## Departure from the issue
Acceptance criterion 1 says that the second run reads only the changed issues. The second run also reads the open issues, one request for each 100. No read of the changes shows an issue that left, and the full read comes only each 24 hours.

## Limits
- A closed issue that left stays in each file until the next full read, 24 hours at most. The gauge of the closed items counts it.
- When an open sub-issue of a closed parent leaves, the count of that parent stays until the parent changes or the next full read. No row selects a closed item, and a reopened parent is a changed issue.

## Rejected alternatives
- **Compare the open issues in the sweep job, and read each missing item by its number.** Rejected: the read model already held the item, the parent kept its count, and the metrics job needed the same check.
- **Use a read of the open issues that the run sends already.** Rejected: only the row `onboard` lists them, later and not in each run. `open_pulls` gives no issues.
- **Read the whole listing more often.** Rejected: it is 112 requests for this repository.
- **Use one file for the two jobs.** Rejected: the sweep lock does not cover the metrics job.
- **Give the metrics job the sweep lock.** Rejected: a long metrics run then stops the sweeps.
- **Increase the time limit or the request budget.** Rejected: that hides the cost of the full reads.
