# Proposal: #10740

## Why
A readiness row that runs a devops command (`devops repos onboard --plan`) let `subprocess.TimeoutExpired` escape. One slow child failed the whole project-review run (`ArgoWorkflowFailed`, 2026-12-19 14:10 UTC).

## What Changes
A command row that runs out of time gets the state `not readable` with the timeout text. The run goes on.

## Capabilities
Modified: `roadmap-project-review-readiness`.

## Impact
A slow child command no longer fails the project-review run. The cause of the slow child stays in #10641.

## Feasibility
The Workflow log of `project-review-1797689220` shows the `TimeoutExpired` traceback from `readiness.py`. The new test fails before the change and passes after it.

## Existing Tool Considered
None needed. The change adds one exception type to an existing `except` clause.
