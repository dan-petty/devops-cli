# Proposal: #12021

## Why
The temporary folder of phase `prepare` of WorkflowTemplate `roadmap-alternatives` is too small for the clone that the phase makes (#12021). It makes a shallow clone of the repository of the item in `/tmp`. The volume at `/tmp`, `prepare-tmp`, has a limit of 256Mi, and a shallow clone of `dan-petty/devops-cli` uses 258 MiB. The kubelet reads the use of a volume from time to time and evicts the pod when the use is above the limit. The run of #12005 on 2026-12-28 failed for this reason.

## What Changes
The volume `prepare-tmp` of WorkflowTemplate `roadmap-alternatives` has a limit of 1Gi.

## Capabilities
- `roadmap-alternatives/agent`: the temporary folder of phase `prepare` holds the clone of each repository of the Service.

## Impact
The kubelet does not evict an alternatives run for the size of its clone. The pod can use 768 MiB more of the disk of its node while it runs. No other volume changes. The change fits one pull request.

## Feasibility
- `src/devops_cli/roadmap/alternatives_phases.py` clones with `depth=1` into a `tempfile.TemporaryDirectory`, which is below `/tmp`.
- `du -sm` of `git clone --depth 1` of commit `4ddd28487` gives 258.
- `k8s/devops/workflowtemplate-stage.yaml` gives its volume `prepare-tmp` the same limit of 1Gi.
- LimitRange `scratch-disk` (`k8s/devops/limitrange.yaml`) sets a default limit of 10Gi of ephemeral storage for each container and no maximum, so it accepts 1Gi.
- `ValidatingAdmissionPolicy` `roadmap-service-jobs` checks the names and the type of the volumes, not their size.

## Existing Tool Considered
Kubernetes `emptyDir` with `sizeLimit` is the standard control for this need. The change sets its value and adds no code.
