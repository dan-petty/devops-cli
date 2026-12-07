# Design

## Decisions

### Fire at 3 with no wait

The gauge counts consecutive stops of one class, so the count is the delay. `for: 0m` fires on the third stop. A longer wait would hide it.

### Select the service job and group by repository and class

The expression selects `job="roadmap-service"` and takes `max by (repo, class)`. It names no `pod` or `instance`, so a new pod gives the same alert series and does not silence it.

### Severity warning in the group roadmap-service

The Service still runs, and a person reads the failure class first. The alert joins the group that holds the other job failure alerts, with its fixture already in `ROADMAP_SERVICE_GROUP_TESTS`.

## Rejected alternatives

- A new rule group `roadmap-pipeline`. Rejected: it needs a new fixture file, a new constant and a new group test entry for one rule.
- Fire above 3. Rejected: a fourth stop is too late.
- A long `for` wait. Rejected: the count is the delay.
- Select a pod or instance. Rejected: a new pod starts a new series and hides the repeated failures.
