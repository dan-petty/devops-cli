# Design

## Decisions

- The table names the kind of the workload. The template holds the one pod matcher of each kind, so a table writes no regular expression.
- The default is `Deployment`, the kind of each table of today.
- The suffix takes the Kubernetes alphabet with no vowel, so a name part such as `db` or `proxy` of another workload is mostly not read as a suffix.

## Rejected alternatives

- A field with a free pod pattern: each table would repeat a pattern that the kind gives.
- A join with `kube_pod_owner`: Loki holds no owner label.
