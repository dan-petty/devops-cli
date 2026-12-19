# Proposal: #10632

## Why
`devops repos onboard <repo> --plan` exits 1 on drift. The project review reads that code as NOT_MET, as designed, but the command metrics recorded it as `error`: 102 of 124 runs of the group `repos` in 24 hours.

## What Changes
A plan that finds drift (pending, waiting, missing or invalid rows) raises `VerdictExit(1)`, so the status is `verdict`. A failed or not readable row, and any finding of a `--confirm` run, stay `error`. The exit code does not change.

## Capabilities
Modified: `repos-onboard` (cli).

## Impact
The error rate of the group `repos` shows real failures only. `readiness.py` needs no edit.

## Feasibility
`OnboardReport` gets `drifting` and `failed`; `failing` is their union. Tests: `tests/commands/test_repos_onboard.py`.

## Existing Tool Considered
`VerdictExit` of `devops_cli.core.cli` (#9220) already covers a verdict exit. The change adds no new mechanism.
