# Proposal: The domain hook runs both scans of a push at the same time

## Why

At a push, the hook `gitleaks-domain` starts gitleaks two times, one after the other. On a busy workstation, each start takes about 2.3 s of CPU, also for `gitleaks version`. Thus the hook needs 7.8 to 8.3 s, and its limit is 5 s. On 2026-12-25, more than ten pushes in a row of one branch ended at this limit, although no commit named the domain.

## What Changes

- `.pre-commit-config.yaml`: the scan of the diffs and the scan of the messages and the names run at the same time, and the hook reads the result of both from one pipe. The limit of the hook goes from 5 s to 8 s.

## Capabilities

No requirement changes: `ci-gitleaks` says what the hook refuses, not how long it takes.

## Impact

A push on a busy host passes the hook in the time of its slower scan. The limits and the rest of a push add up to 119 s, which is less than the 120 s of the agent shell. No code of `src/` changes.

## Existing Tool Considered

The shell runs a command in the background and waits for it. gitleaks has no option that scans a git range and a text in one run. The change adds no dependency.
