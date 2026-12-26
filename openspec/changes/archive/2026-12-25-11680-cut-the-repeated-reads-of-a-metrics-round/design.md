# Design

## Decision

`_updated_clone` decides if the clone is up to date from the time and the size of `.git/FETCH_HEAD`. Git empties that file when a fetch starts and writes one line for each branch when it ends. So an empty file is a fetch that runs or that failed, and the row then reads GitHub. The limit of 15 minutes is the interval of the CronWorkflow of the row.

The row reads the file from the git objects of `refs/remotes/origin/HEAD`, and not from the work tree, which another row can change at that moment.

A repository with no clone fails its round with the message `run_metrics_clone_missing`, as before, because the release gauges need the clone too.

## Rejected alternatives

- Read the names of `openspec/changes` from the clone too, as the issue says. The gauge does not count `stale_change`, so the row needs no read at all.
- A hold of the two files in the shared cache, as for the traffic. The clone is there and costs no key.
- `git fetch` in the metrics row. It writes in the clone that the row `watch` updates at the same time, and it costs a request to the git server for each repository in each round.
- Take away the visibility read too. The listing snapshot and the issue cache use it for each ACL user (ADR 0071 item 8), and the limit holds with it.
