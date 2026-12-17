# Design

## Decisions
- The flag gives exit 0 for each row state, because the gauge counts `failed` rows in the state `drift` and not readable rows in the state `not_readable`, and each state has an alert.
- An error that stops the run keeps its non-zero exit, so the Job ends `Failed`.
- The flag needs `--all`, because only `--all` sets the gauge.

## Rejected alternatives
- Exit 1 for `failed` or `not readable` rows only: a template pull request with red checks gives a `failed` row, so the Job would still fail each night.
- A change of the exit code of `--all --plan` without a flag: a person or a script that runs the check reads the exit code.
