# Proposal: #8169

## Why

The first live stage Job on three containers (#6814, runner `v0.271.10`, item #7971) failed. `prepare` ended with exit 0. `agent` ran about 2 minutes, and the kubelet evicted the pod: `Usage of EmptyDir volume "agent-tmp" exceeds the limit "1Gi".` The `publish` container never started. #6814 set `agent-tmp` and `agent-home` to 1Gi, and the `agent` of the runner template has 4Gi on each.

## What Changes

- `k8s/devops/cronjob-stage.yaml` sets `agent-tmp` and `agent-home` to 4Gi, the sizes of `agent` in `cronjob-runner.yaml`.

## Capabilities

### Modified Capabilities

None. No spec states the size of a volume.

## Impact

- A stage pod may use up to 8 Gi more of node storage before the kubelet evicts it. The implement runner pod has the same limits.

## Feasibility

- The event of the pod names `agent-tmp` and its limit. `cronjob-runner.yaml` gives `agent-tmp` 4Gi (a build passed 1 GiB in 3.5 minutes, #7953) and `agent-home` 4Gi (the uv cache is 1.16 GB, #3700).

## Existing Tool Considered

The Kubernetes `emptyDir.sizeLimit` field already holds the limit. The change adds no tool.
