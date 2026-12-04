# Design

## Decisions

- **One read.** `watch` calls `_read_watch_state` one time and returns `verdict(state)`. A caller that must wait for the checks uses `devops pr monitor`. The watch row of the Service reads the open pull requests every 3 minutes, so it needs no loop in the step.
- **`[skip ci]` gives PENDING.** `verdict` returns None for a head whose commit message holds `[skip ci]`. `watch` maps None to PENDING in its return statement, so the command always prints one verdict. `_read_watch_state` sets no `commit_message`, so the command does not get this answer today. The change keeps the read as it is.
- **A failed read raises.** With no loop, the step has no next read. The error goes to the command, which prints "Could not watch PR #<n>" and exits with code 1. The retries of the GitHub session stay in effect for each read.

## Rejected alternatives

- **Keep block mode and remove only the default.** `git grep -n "step watch"` finds no caller of the command, and `devops pr monitor` (`src/devops_cli/github/pr_monitor.py`) already polls a pull request with its own read-failure limit (`_MAX_CONSECUTIVE_READ_FAILURES`, `pr_monitor.py:643`). Two poll loops with two failure limits do one job.
- **Call `monitor_pr` from the step for block mode.** `monitor_pr` gives a `PRMonitorResult` and not a `WatchVerdict`, so the step needs a map between two verdict types for a mode that nothing calls.
