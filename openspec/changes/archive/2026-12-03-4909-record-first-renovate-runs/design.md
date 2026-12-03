# Design

## Decisions

- **Count pushes, not pull requests.** A push to an open branch starts the checks again but opens no pull request, so a pull request count misses the CI load that the item protects. A push is one head commit of a `renovate/` branch that started a `pull_request` run of actor `dan-petty-renovate[bot]`.
- **Set the limit at 150 pushes a week.** The first full week, with its backlog, gives 115. The steady rate of 7 to 11 pull requests a day gives about 56 to 89 pushes. A week above 150 calls for a change of `groupName`, `schedule` or `prConcurrentLimit` in the shared preset of dan-petty/infra, not for a new limit.
- **Use the first full Monday-to-Sunday week of the CronJob.** The CronJob exists since 2026-11-16 19:20 UTC, so 2026-11-23 to 2026-11-29 is the first full week. The partial week after it is shown as known so far.
- **Take the request counts from dan-petty/homelab#366.** The info log has no HTTP statistics, so a Job of `debug` level gave the counts.

## Rejected alternatives

- **Keep 40 pull requests a week.** It fails in each week, because the steady rate alone is 49 to 77.
- **Raise the cap of pull requests.** A pull request count hides the pushes of rebases.
- **Lower `prHourlyLimit` to 1.** The burst of 2026-11-23 opened 11 pull requests in 3 minutes with the default 2, so the limit is not the working throttle, and a lower value would not be proved to work.
- **Wait for the week of 2026-11-30 to 2026-12-06.** The item names the first full week, which is over.
