# Design

## Decisions
- One helper, `git/network.py: run_git_network`, for the calls that read GitHub. Other git calls are local and keep `run_subprocess`.
- The limits go on the command line with `-c`, not in the environment, because the devcontainer sets `GIT_CONFIG_*` keys of its own that an environment value would replace.
- Low speed: 1000 bytes per second for 30 seconds. Timeout of each attempt: 120 seconds. Retries: 2, with an exponential wait of 2 and 4 seconds.
- `GitNetworkError` is a `GitOperationError`, so each caller that catches the parent still works. It sits first in `CLASS_BY_EXCEPTION`.
- The class `network` is handled: `_count_failure` does not count it, so no row is suspended for it.

## Rejected alternatives
- A timeout in `run_subprocess` for all commands: it changes every caller, and long commands such as a clone need the 30 minutes.
- A retry of the whole row: it repeats work that has no failure.
- Full severity labels on the counters: issue #10631 owns them.
