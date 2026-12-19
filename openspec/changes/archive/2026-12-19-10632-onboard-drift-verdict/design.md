# Design: #10632

Drift states are `pending`, `missing` and `invalid`, and `waiting` in a plan. Failure states are `failed` and `not readable`. The command raises `typer.Exit(1)` for a failure or for a `--confirm` run, else `VerdictExit(1)`. Both exit with code 1.
