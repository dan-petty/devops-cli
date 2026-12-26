# Proposal: The watch of hung test children accepts a process that just ended

## Why

`HungChildWatch.kill_survivors` read whether a watched process still ran, and then sent SIGKILL to it. A process that was reaped between the two steps gave `ProcessLookupError`. On a busy host this failed a test that had passed, and the watch left the other pidfds open.

## What Changes

- `tests/support/hung_children.py`: the watch sends SIGKILL with no check before it, takes `ProcessLookupError` as a stopped process, and closes each pidfd in each case.

## Capabilities

No requirement changes: only test support changes.

## Impact

A test that uses the watch no longer fails for a child that ends at that moment. A process that still runs gets SIGKILL as before. No code of `src/` changes.

## Existing Tool Considered

`contextlib.suppress` of the standard library covers the need. psutil also ends a process tree, but it names a process by its pid and start time and not by a pidfd. The change adds no dependency.
