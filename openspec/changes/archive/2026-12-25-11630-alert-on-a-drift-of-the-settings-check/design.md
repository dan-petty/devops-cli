# Design

## Decisions

- **The command counts, not the exit code.** Exit code 2 of `tofu plan` also comes from an ignored attribute such as `etag` (#9748). `devops tf drift` knows the counted changes, so the gauge takes the number from its report.
- **A failed check sets nothing.** Its value would be a guess. `GitHubSettingsDriftFailed` reports it. The value of the last good run stays for at most 2 days, so a drift that was found before does not end with a failed run.
- **`tf.stacks` bounds the labels** (rule TM3 of `docs/SERVICE_PATTERNS.md`). A run in another folder sends no series.
- **One instance for each root.** Each process of a pod has an instance of its own, because counters need it. A gauge of the last check needs the opposite: with one instance for each pod, the value of yesterday stays beside the value of today for 2 days. CronJob `repos-drift` solves it in the same way.
