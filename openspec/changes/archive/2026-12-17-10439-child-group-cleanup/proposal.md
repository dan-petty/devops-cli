# Proposal: #10439

## Why
A child of a call with a private `TMPDIR` can leave a process behind. `kustomize` stops `git` at its
own time limit, and a helper of `git` can continue to write below the `TMPDIR`. The removal of the
folder then fails with `ENOTEMPTY`, and that error replaces the error of the render. The removal can
also succeed between two writes, and the process then makes the folder again.

## What Changes
Before the runner removes a private `TMPDIR`, it stops each process that has that folder as its
`TMPDIR`.

## Capabilities
- `subprocess-environment`: one added requirement.

## Impact
A process that a `kubectl`, `kustomize` or scanner call starts, and that keeps the `TMPDIR` of the
call, now stops when the call ends. This includes a helper that is made to stay, such as an agent
that caches a key. A process that changes its `TMPDIR` or that the user cannot read is not found.
The scan reads the process table one time for each removal, about 5 ms for 100 processes.

## Feasibility
A script started a child that left a shell loop, which made and filled a folder below `TMPDIR`. On
`origin/main` the call returned, but the loop continued and the folder stayed. With this change the
loop stopped and no folder stayed.

## Existing Tool Considered
psutil, which the runner uses for the stop of a child tree, gives the process list and the
environment of each process. No new dependency.
