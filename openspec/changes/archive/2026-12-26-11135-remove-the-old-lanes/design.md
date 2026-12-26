# Design

## Context

`devops serve --service` starts no row, so `ServiceManager` had a stop event, a list of workers and a Lease that no caller gave it. `run_due_jobs` had a parameter `lane` that no caller set. `devops roadmap sweep` and `devops roadmap metrics` make their due rows from `SWEEP_ROWS` and from CronWorkflow `roadmap-metrics`.

## Decisions

### Retire the start gate

The gate held a new pod unready until it read the sentinel or got the rows Lease. The router has no Lease and runs no rows, and each job reads the sentinel with `require_sentinel` before it works. So the gate protects nothing. The alert, its test and its texts go away with it. The gate was the only decision of ADR 0068, so the record gets the status `deprecated`, and no record replaces it.

### Move the requirements that are still true

Four requirements of `roadmap-service-lanes` describe the clone and the due table, and each has a test. They move to the capability of their subject, so the two old capabilities can go away.

### Keep the interval of the metrics row at 13 minutes

`devops roadmap run` reads the due table, and 13 minutes was the default of the removed setting. A person who set another value sees the change, and the breaking note of the pull request tells it. The schedule of the cluster is in CronWorkflow `roadmap-metrics`.

### Delete the label `lane`

Each row had a lane of its own name, so the label gave nothing that `row` does not give. No dashboard and no alert reads it.

## Rejected alternatives

- **Keep the start gate for a later Lease.** The alert would wait for a condition that cannot occur, and a second Lease has no plan: the sweep has a lock for each repository.
- **Connect the unused parts of #4574 (`repo_tick_due`, `round_interval_minutes`, `reread_item`).** The Workflow has a schedule and a lock, and no measured need asks for a second one.
- **Refuse the removed settings.** The sections `service` and `roadmap` ignore an unknown key. A refusal would stop each pod of a cluster that still holds the key.

## Risks / Trade-offs

- **A dashboard outside this repository can group by `lane`.** The label is empty since the rows left the Service, so such a panel shows no lane already.
- **A cluster can still hold the key `service.lanes`.** The settings ignore it, and the pull request names it.
