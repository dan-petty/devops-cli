# Proposal: #9223

## Why

The runner Job sets `PYTEST_XDIST_AUTO_NUM_WORKERS` to its CPU limit. The stage Job does not. When the stage agent runs `pytest` in devops-cli, `-n logical` starts one worker for each CPU of the node, not of the pod. On a node with 48 CPUs that is about 13 GB for a pod with a CPU limit of 1. The peaks of stage agents reached 15.86 GiB, and 46 stage pods were killed for memory in 7 days, all on that node (#9223).

## What Changes

- `k8s/devops/cronjob-stage.yaml` sets `PYTEST_XDIST_AUTO_NUM_WORKERS` to `"1"` on the container `agent`, which equals its CPU limit.
- `k8s/devops/roadmap-service/admissionpolicy.yaml` adds the name to the plain env list of a stage Job, and requires on the stage `agent` that the value equals the CPU limit, as it does for the runner. Both changes are in one commit, since the policy refuses a stage Job that sets a name that its list does not hold.
- `docs/CLUSTER.md` names the variable in the paragraph on the stage admission policy.

`agent.py` already passes the name from the pod to the shell of the agent, so it does not change.

## Capabilities

### Modified Capabilities

- `roadmap-stage/job`: a new requirement, the stage agent bounds its test workers.

## Impact

- `k8s/devops/cronjob-stage.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `docs/CLUSTER.md`

## Feasibility

Confirmed in the manifests: the runner CronJob sets the variable (`cronjob-runner.yaml`) and the stage CronJob does not. A server-side dry run of the policy compiles the new expressions. The data of the issue (Prometheus, 7 days) shows 46 memory kills of stage pods, all on the node with 48 CPUs. It does not show that `pytest-xdist` caused each peak, so this change closes the gap with the runner and does not explain every peak.

## Existing Tool Considered

`PYTEST_XDIST_AUTO_NUM_WORKERS` is the documented variable of pytest-xdist for this case, and the runner already uses it. The Downward API would keep the value equal to the limit, but the policy refuses `resourceFieldRef`.
