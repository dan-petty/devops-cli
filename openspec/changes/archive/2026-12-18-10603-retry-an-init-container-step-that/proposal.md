# Proposal: #10603

## Why
#10603: an init container `prepare` that exits 75 does not run again. Argo records no `exitCode` for an init container, so `asInt(lastRetry.exitCode) == 75` is false and the workflow ends with `retryStrategy.expression evaluated to false`.

## What Changes
The `retryStrategy.expression` of `roadmap-alternatives` and `roadmap-resolve` also matches `lastRetry.message` that ends in `exit code 75)`. These are the only templates whose init container `prepare` can exit 75: the `prepare` of `stage` records the end in the state file and exits 0, and the init container of `roadmap-implement` is a native sidecar. A manifest is observable, so the change has a spec delta.

## Capabilities
Modified: `roadmap-resolve-schedule`.

## Impact
Two WorkflowTemplates. A failed `prepare` with exit code 75 now retries up to the limit.

## Feasibility
Command output: the failed Workflow `devops-cli-alternatives-devops-cli-10588-712b983f68` has node message `prepare: Error (exit code 75)` and no output exit code. The Argo Workflows retry documentation lists `lastRetry.message` as a field of the expression. The change fits one pull request.

## Existing Tool Considered
The documented expression field `lastRetry.message` covers the need, so no code is built.
