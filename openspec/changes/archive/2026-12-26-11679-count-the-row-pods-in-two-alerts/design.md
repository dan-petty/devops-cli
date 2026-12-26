# Design

## Decisions

### Both rules read `job=~"roadmap-.+"`

The expression matches the Service, the stage Jobs and each row pod, as `RoadmapServiceGitHubRequestsHigh` does. A new row needs no change of a rule. Both rules keep the form of #2505: the first sample of a series counts in full, and a pod that ended before the hour does not count again.

### The floor of the model request alert is 1,500

The pods work in bursts, so the largest normal hour is 7 times the median. The floor is above that hour (1,191, and 1,234 with `increase` alone in the issue) and 1.6 times the highest count that stayed for 30 minutes (920), which is the count that the alert waits for. The write limit has the same distance to its largest hour: 600 is 1.7 times 357. The limit follows the median again when the median is above 500 requests an hour.

### The write limit stays at 600

The largest hour of all roadmap jobs in 7 days is 357 writes. The alert has no wait, so the distance to a normal hour must stay large.

## Rejected alternatives

- **A larger factor, such as 8 times the median.** It gives 1,370 today. The median of the last two days is about 360, so the limit would go to 2,900 in a week, and a loop of 2,000 requests an hour would stay quiet.
- **Keep the floor of 352.** The limit is then 514, and normal bursts were above it in 15 of 154 hours.
- **One limit for each row.** The alert tells that the spend of the installation runs away. The query in `docs/CLUSTER.md` names the row.
- **List the rows in the selector.** A new row is then out of the count until a person adds it. This is the fault of the issue.
