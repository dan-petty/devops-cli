# Design

## Decisions

### The expression is a bare sum of the Pending phase

`sum(argo_workflows_gauge{phase="Pending"})`. The gauge carries one label, `phase`, so a bare `sum` drops it and the recorded series carries no label. The rule has no `job` selector, because the controller, not a roadmap pod, serves the gauge.

### The group and the name

The rule joins `roadmap-service-recording`, which already holds the recorded row work series and has a promtool case file. The name `devops_cli:roadmap_pending_work:sum` has the form `level:metric:operations`.

### One pin test for the served series

`argo_workflows_gauge` and the record name join `SERVED_SERIES`, and one test asserts both entries, so the list keeps the series that the rule reads and records.

## Rejected alternatives

- `sum(devops_cli_roadmap_row_queue_items)`. Rejected: only the rounds of the Service rows send this gauge, and the move removes the poll and the lanes that send it.
- `sum(argo_workflows_locks_pending)`. Rejected: it counts lock requests, not Workflows, so the start page and the queue panel would show two numbers for one queue.
- A new group with a new case file. Rejected: it adds a group and a file for one rule.
- A pytest test that reads the values file. Rejected: `docs/TESTING.md` says a test that reads a manifest is no proof; promtool proves the rule.
