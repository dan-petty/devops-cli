# Design

## Decisions

- **One row.** Only the row of 4 CPUs and 11Gi has two complete live runs of the checks of devops-cli. A second row would be a table with no data to fill it. The change adds no new row, gate, cap or retry.
- **The table stays a tuple.** `RUNNER_SIZES[0]` is the row that `job_launcher`, `fix_checks_row`, `infra_plan` and `infra_apply` already read, and a later measure can add a row without a new name. `fix_checks_row.py` has one constant for the row.
- **No plan count.** The implement round gives `RUNNER_SIZES[0]` to the Job. A failure to read `tasks.md` for the size can no longer stop the create.
- **The policy and the table change together.** The expression of the admission policy admits `4`/`11Gi`. The comment of the policy names the table.
- **The query.** `max_over_time((init or app or last)[{range}:5m]) == 1`, as `count by (namespace, container, reason)`. The subquery steps by 5 minutes. A series of the init container metric and a series of the container metric have different label sets for the same container, so `or` keeps both. The third operand, the last end reason, keeps a container that restarted, such as `service`: it is running at the sample, so only the last end reason shows its kill. A test with `promtool test rules` shows an init container, a container that restarted and a container of namespace `devops` in the answer, and a container of another namespace out of it.

## Rejected alternatives

- **Keep a small row for a Node repository.** The row has no measure on a run of the checks of a Python repository, and the Service does not know the language of the plan.
- **A small row with 8Gi or more.** The 2-worker run needs about 10.5 GiB, so any row below 11Gi has no run that ends.
- **A retry on the larger row after an OOM kill.** AGENTS.md rule 2 and the issue forbid a retry and a cap.
- **A recording rule for the init container kills.** The query reads the kube-state-metrics metrics directly, as the other facts do.
