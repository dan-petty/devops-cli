# Proposal: #11122

## Why
The CI job `Browser` runs its tests in one process (#11122). The layout checks grew, and the job now needs most of its limit of 2 minutes. A slow runner takes it above the limit, and GitHub then cancels the job.

## What Changes
- `make test-browser` gives no `-n 0`. The target then uses the worker count of `addopts`, one worker for each logical core.

## Capabilities
None. The same tests run with the same checks.

## Impact
The job uses all cores of its runner. Each test starts its own Chrome and writes to its own `tmp_path`, so the workers share no state. The change fits one pull request.

## Feasibility
- `addopts` holds `-n logical --dist worksteal`, and a GitHub runner of a public repository has 4 logical cores.
- The browser tests open no port and use no fixed file.

## Existing Tool Considered
pytest-xdist, which the project already uses for all other tests.
