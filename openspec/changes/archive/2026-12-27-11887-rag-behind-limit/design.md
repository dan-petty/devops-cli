# Design

## Decisions

- **The limit is 1,800 seconds.** In 7 days 4 gaps were longer than that: 30, 36 and 40 minutes on 21 and 22 December, and 178 minutes on 26 December, when a release made the index read all files again. The longest one below the limit had 23 minutes, on 22 December, before the pass sent one embedding request at a time (#11622). Since 26 December 10:00 UTC the longest one had 8.5 minutes.
- **The lookback stays one hour.** A longer one keeps the alert of a repository that a person removed from the list. A pass with a failed repository also fires `ArgoWorkflowFailed`.

## Rejected alternatives

- **A waiting time (`for:`) with the old limit.** It puts the limit in two numbers, and it starts again when the alert has another label set.
- **The repository with the most changes at the end of the pass.** The others are then on time, but that one is still late.
