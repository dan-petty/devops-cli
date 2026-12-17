# Proposal: #10364

## Why
CronJob `repos-drift` fails each night when a repository differs from the baseline. The gauge `devops_cli_repos_drift_rows` and its alerts already report that state, so `KubeCronJobJobFailed` reports the same state a second time and cannot show a check that broke.

## What Changes
- `devops repos onboard --all --plan` takes `--exit-zero`. With it, a row off the baseline or a row that is not readable does not change the exit code.
- CronJob `repos-drift` passes `--exit-zero`.

## Capabilities
- `repos-onboard/cli`: modified requirement "The drift check reads every Service repository".

## Impact
A run without the flag keeps exit 1. A failed Job of `repos-drift` now means that the run stopped with an error.

## Feasibility
A manual Job of CronJob `repos-drift` on v0.374.0 on 2026-12-17 ended `Failed` with 0 rows that were not readable and 10 rows off the baseline over 9 repositories.

## Existing Tool Considered
Kubernetes `podFailurePolicy` cannot make a Job succeed on a given exit code. A shell wrapper in the manifest that maps exit 1 to 0 would also hide an error that exits 1. `ruff check --exit-zero` is the convention that the flag follows. The change is small: one option and one manifest line.
