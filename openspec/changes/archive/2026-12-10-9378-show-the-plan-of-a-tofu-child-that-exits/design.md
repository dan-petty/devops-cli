# Design

## Decisions

- **Write the stdout in `_run_tofu`, and leave `tofu_failure` as it is.** `tofu_failure` also serves `tf show -json` in `analysis.py`, which has no stdout to show. The one place that runs a visible child decides what to write.

## Rejected alternatives

- **Put both streams in the error.** A failure of `init` would then carry its progress lines in the error text, and the plan would sit inside an error line.
