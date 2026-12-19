# Proposal: #10637

## Why
Of 100 sampled `Service job execution failed` lines in 24 hours, 62 were `git fetch --prune` or `git ls-remote --heads` that failed on the network. One call waited 300 seconds with no limit and no retry, and the whole row ended as `error`.

## What Changes
- Each `git fetch` and `git ls-remote` of the Service gets `http.lowSpeedLimit`, `http.lowSpeedTime` and a timeout, and is tried again twice with a wait of 2 and 4 seconds.
- A network failure that stays raises `GitNetworkError`, the failure class `network`. The Service logs it as a warning with `error_class=network` and `severity=handled`, and no row is suspended for it.

## Capabilities
No new capability. The change adds the failure class `network` to `roadmap/failure.py`.

## Impact
`run.py` (clone fetch), `git/worktree_add.py` (`read_remote_heads`), `roadmap/clone_git.py`, `server/service.py` (log level). The `result` label of `devops_cli_service_jobs_total` stays `error`. The severity labels of the counters stay with #10631.

## Feasibility
The 300000 ms is not the wait of `run_subprocess`, which is 1800 s. It is the connect wait of libcurl, for which git has no setting; the timeout of each attempt bounds it. A round that fails does not pause the lane: `PauseGate.after` reads only identity refusals and GraphQL holds. The pause of a row comes from `FailureLedger`, which now ignores the class `network`.

## Existing Tool Considered
`tenacity` (already a dependency, used in `core/process.py`) does the retries. The low-speed limit is a setting of git itself.
