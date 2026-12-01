# Proposal: #8005

## Why

An implement Job of a plan that names at most 10 files has 1 CPU. The pre-push hook of dan-petty/devops-cli ends `devops ci` at 40 s, and its rows do not end in that time on 1 CPU. On 2026-12-01 the build of #7970 stopped at this check after 8.9 million tokens, and no change of the item can fix it.

## What Changes

- The small row of `RUNNER_SIZES` has 2 CPUs. Its memory stays 5Gi. The large row stays as it is.
- The admission policy `roadmap-service-jobs` admits the new row. It also admits an update that keeps the pod template, so the update of a running Job of the old row passes.

## Capabilities

### Modified Capabilities

- `roadmap-implement-job/runner-job`: The Service sizes the runner Job from the plan
- `roadmap-implement-runner`: The policy admits only the sizes in the table

## Impact

- Each implement, fix-checks and fix-conflict Job of the small row requests 1 CPU more. The namespace holds no CPU quota.
- During a rollout, the old Service can try to create a Job of 1 CPU after the new policy is in force. The cluster refuses it, the Service releases the item, and a later round creates it.

## Feasibility

On a devcontainer with an empty `PYTHONPYCACHEPREFIX`, the command of the hook took 33 s under `taskset -c 0` and 22 s under `taskset -c 0,1`, on 2026-12-01. The cluster node is slower, and the stop of #7970 shows the exit code 124 of `timeout` on 1 CPU. A run on the cluster node with 2 CPUs is not proven before the rollout.

## Existing Tool Considered

The Kubernetes resource request and limit, already in use. The change adds no tool.
