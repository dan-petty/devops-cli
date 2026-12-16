# Design

## Decisions

- **Run id.** The `metadata.uid` of the Job from the create response. `ClusterJobs.create` gives it to a `created` callback, so each caller of `create` keeps its return value.
- **Member of `runs:all`.** A member of the two repository indexes is the uid. A member of `runs:all` is `<owner>/<name>:<uid>`. The record key holds the repository, so a read of all repositories cannot find a record from the uid alone.
- **Reconcile.** The `recover` row runs `reconcile_runs` before `recover_checkouts`, which deletes stale units. The step reads the open records before it lists the Jobs, so a Job that the Service creates during the step is never marked gone. It makes no cluster request when no record is open.
- **Counts.** The agent phase writes `out/counts.json`. `publish` reads it as data with the model `RunCounts`, which takes numbers and short names only, and writes it to `/dev/termination-log`. The Service validates the message with the same model.
- **Limit names.** `max_requests`, `max_tool_calls`, `repair_rounds`, `deadline` and `token_budget`.
- **ACL.** The user of the Service pod is `router` (#4563), so `router` gets the patterns. The user `brain` gets none.
- **Links.** Grafana Explore URLs on the datasources `loki` and `tempo`. The window starts at the start record and ends at the end time, or now while the Job runs.

## Rejected alternatives

- A fourth index of the open records: a pipeline of `HMGET` reads the index of one repository fast enough.
- The termination message policy `FallbackToLogsOnError`: it puts log text in the message.
- A read of the spend ledger in `publish`: each container has its own ledger file.
- A record that the pod writes: the pod has no path to `valkey-roadmap` and does not know its uid.

## Limits

- A Job that is deleted between its end and the next round of `recover` (3 minutes) is `gone` and has no counts.
- `started_at` is the time of the create, so the time of a fix Job that waits suspended counts.
- A link uses `grafana.url` as it is. In the cluster ConfigMap that is the address inside the cluster.
