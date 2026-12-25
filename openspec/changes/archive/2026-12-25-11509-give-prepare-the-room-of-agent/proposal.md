# Proposal: #11509

## Why

The build Workflows of the roadmap Service fail because their `agent` pod finds no node. On 2026-12-25 from 04:00 to 07:50 UTC, 11 implement Workflows ended. The Service stopped 5 of them, because their `agent` pod was unschedulable for 10 minutes. Each of the 5 items did no work and needs a new run.

There are two causes:

1. **The first pod chooses the node, and it asks for too little.** The claim `run` binds to the node of the first pod. The pods `prepare`, `agent` and `publish` mount this claim, so all three run on one node. `prepare` requested 512 Mi, and `agent` requested 23 Gi. So the scheduler put `prepare` on a node that can never hold `agent`. In all 5 stopped Workflows, `prepare` ran on a node with less than 23 Gi free. In each Workflow that ended well, it ran on the largest node.
2. **`agent` asks for much more memory than it uses.** The request of 23 Gi comes from a peak of 15,438 MiB in the 7 days to 2026-12-14. In the 7 days to 2026-12-25, the highest working set was 5.14 GiB over 63 implement pods and 5.75 GiB over 73 fix-checks pods. The owner rule of 2026-12-14 is the highest working set of 7 days plus 50 %, rounded up. By this rule the size is 9 Gi.

## What Changes

- The pod `prepare` of WorkflowTemplate `roadmap-implement` requests the CPU and the memory of the pod `agent`, with its sidecar: 4.05 CPU and 9,280 MiB.
- The default runner size goes from 4 CPU and 23 Gi to 4 CPU and 9 Gi: in the CronJob template `devops-cli-runner`, in WorkflowTemplate `roadmap-implement` and in the size rule of the policy `roadmap-service-jobs`.
- The documents name the new measurement, and the behavior of a run that needs more memory.

## Capabilities

### Modified Capabilities

- `roadmap-implement-job/runner-job`: the size of the default runner Job and the request of `prepare`.
- `roadmap-fix-checks`: the size of the fix-checks Job.

## Impact

- Manifests: `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/runner-sizes/base/cronjob-runner.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, and one comment in `k8s/devops/configmap-roadmap-limits.yaml`.
- Documents: `docs/CLUSTER.md`, `k8s/README.md`.
- No Python behavior, setting, command, metric or prompt changes.
- A run of the whole devops-cli test suite does not fit in 9 Gi. See the risk in `design.md`.

## Feasibility

**Premise verdict:** holds

- `test_the_prepare_pod_of_an_implement_workflow_asks_for_the_room_of_the_agent_pod` fails on the base.

## Existing Tool Considered

Kubernetes has the tool: the scheduler places a pod by its request, and the storage class binds the claim to the node of the first pod (`WaitForFirstConsumer`). The change uses the request and adds no code.
