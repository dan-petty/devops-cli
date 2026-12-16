# Design

## Decisions

- **Two failed events in `burn_rate_hours`.** The owner decision on #10320 says that a single failed event files none. A Sloth SLI that counts objects that still exist keeps one slow Job in each short window, while the 28-day count passes 20. A counter SLI whose page alert holds for 1 hour has 2 or more failed events in that hour already, so the guard changes nothing for it. For `runner-jobs/duration` the count is of slow Job objects that still exist, so the guard holds back 1 object only, and 2 old slow Jobs can open an incident (#10339). `increase` extrapolates, so the step rounds the count.
- **A repository name only when it is public.** The incident issue is public text, and `service.repos` can hold a private repository. A read that fails reads as not public. The label `repo` stays out of `ALLOWED_ALERT_LABELS`, so no other alert publishes it.
- **A failed query is kept for the run.** Each failed SLO costs one bounded read, so many rows of one SLO cannot pass the deadline of the CronJob.

## Rejected alternatives

- **`repo` in `ALLOWED_ALERT_LABELS`.** Rejected: `allowlisted_alert_labels` masks only hosts and secrets, so the name of a private repository would reach a public issue.
- **Failed events over the 28-day window.** Rejected: one slow Job from days ago and one slow Job now would pass, and the alert burns on one Job only.
- **A change of the SLI of `runner-jobs-duration` in this change.** Rejected: it changes recording rules, their promtool cases and the dashboards. #10339 holds it.
