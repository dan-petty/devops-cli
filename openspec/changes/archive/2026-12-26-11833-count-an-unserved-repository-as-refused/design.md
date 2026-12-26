# Design

- **The error names the exit code.** `own_brain_ids` raises its `ValidationError` with exit code 2, and `_brain_errors` stops the command with the code of the error. Exit code 2 for each `ValidationError` of a brain command is a wider change: a private scope in a process that is not the endpoint would then exit 2 too, and the endpoint never gives that error.
- **An error, and no empty answer.** `brain list` without `--own-ids` gives an empty page for such a repository. The caller of `--own-ids` takes a missing id for a note that the brain does not hold, so it needs the error.
