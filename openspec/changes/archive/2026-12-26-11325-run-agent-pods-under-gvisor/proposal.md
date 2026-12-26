# Proposal: #11325

## Why

Rule SC4 of `docs/SERVICE_PATTERNS.md` says that code that a model gives runs in a pod under gVisor, or in `bubblewrap` on a host. The agent pods of the roadmap do neither, so a defect of the kernel of the node is open to each command that a model runs. `bubblewrap` needs a user namespace, which the `RuntimeDefault` seccomp profile of the pod refuses (#2695). ADR 0061 defers gVisor until a run of the phases passes under `runsc`.

## What Changes

- The pod of `agent` of WorkflowTemplate `roadmap-implement` and the pod of `roadmap-stage` run under RuntimeClass `gvisor`.
- Both pods get three annotations that share the volume of the Argo executor between the containers, so the executor sees the end of a container.
- `prepare` of `roadmap-implement` selects the nodes of the class and requests 9296Mi, the request of the pod of `agent` with the 16Mi overhead of the class.
- The container `agent` of `roadmap-stage` starts under `tini -s`, as that of `roadmap-implement` does since #11331.
- Two kube-linter checks hold these rules: `agent-pod-sandbox` and `gvisor-argo-volume`.
- `SECURITY.md` names the class as a compensating control of the exception to rule 6, and ADR 0061 gets a status line.

The change fits one pull request. The trial of the issue runs after the release (`tasks.md`, group 3).

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `argo-workflow-templates`: the sandbox of the agent pods, and the volume of the Argo executor under gVisor.

## Impact

- `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`, `.kube-linter.yaml` and the documents. No Python code changes.
- Work on many small files is slower under gVisor. In one run of 2026-12-24, `make install`, the hook installation and `tests/git` took 1.7 times as long as under runc.
- Prometheus holds no memory value for a pod under the class: `container_memory_working_set_bytes` reads 0 for each container (read on 2026-12-26). So a later size check of `agent` needs `kubectl top pod --containers`, which gives the value.
- The pod of a runner Job (CronJob `devops-cli-runner`) stays under runc.

## Feasibility

**Premise verdict:** holds

- dan-petty/infra#653 and dan-petty/homelab#1765 are closed. The live RuntimeClass `gvisor` has the handler `runsc`, an overhead of 16Mi and the node selector `node-restriction.kubernetes.io/gvisor: "true"`, and each node carries this label (read on 2026-12-26).
- Plain pods with the runner image under the class, on 2026-12-26:

  | Check | Result |
  | --- | --- |
  | `uname -r` | `4.19.0-gvisor` |
  | A file event of another container in a shared `emptyDir` | none in 45 s, and at once with the three annotations |
  | 60 orphans of a command, 4 s later | 60 zombies, and none with `tini -s` |
  | A sidecar on `127.0.0.1` | answers in 0.03 s |
  | `argoexec` from an image volume, as the Argo pods mount it | starts on two nodes, exit 0 |

- The source of Argo Workflows v4.1.8 (`workflow/controller/workflowpod.go`) joins the `podSpecPatch` of the spec and of the template, so the grace time of 120 s stays.
- Not measured before the release: the end of an Argo step, `PR_SET_DUMPABLE`, the nginx sidecar and one complete unit under the class.

## Existing Tool Considered

gVisor (`runsc`, Apache-2.0) with the RuntimeClass API of Kubernetes covers the need, and the cluster runs both. kube-linter, which the project uses, holds the rules. The change builds no tool.
