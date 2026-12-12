# Design

## Decisions

1. The row `stage` writes the line, in `_submit`, at the one place that knows that the create failed. No Job exists, so the Service is the only actor that can write it, as it does for an `evicted` Job that left no line.
2. The class is `FailureClass.REFUSED_TOOL`. Its action is `wait` and it is no infra class. A refusal of the API (a policy, a quota or a missing right) is a fault of the configuration of the cluster, and a grade that leaves it out would hide the fault. `CLASS_BY_EXCEPTION` gives `ci_infra` to a `ClusterJobError`, which the grade leaves out of its ratio, so the call names the class itself.
3. The line carries `unit=<job name>` and the `effort` of the item, as the check-in line does. It carries no `engine`, because no engine ran.
4. The `409` case (`ClusterJobExistsError`) stays a no-line path: the Job exists, and its own attempt writes the line.

## Rejected alternatives

- Write the line in the row loop of `run.py`. That code does not know the item or the unit name.
- Class `ci_infra` from `CLASS_BY_EXCEPTION`. The grade would leave the line out of its ratio and hide the fault.
