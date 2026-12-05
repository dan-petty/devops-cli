# Proposal: #7412

## Why
NetworkPolicy `argo-workflow-egress` (`k8s/devops/networkpolicy.yaml:125-135`) grants Kubernetes API server (TCP 6443) and object-store egress to any pod carrying the `workflows.argoproj.io/workflow` label. While Service Jobs run with `automountServiceAccountToken: false`, `ValidatingAdmissionPolicy roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml`) does not currently refuse that label key on the Job pod template. Adding an admission rule closes this defense-in-depth gap.

## What Changes
- Add a CEL validation rule to `ValidatingAdmissionPolicy roadmap-service-jobs` in `k8s/devops/roadmap-service/admissionpolicy.yaml` rejecting any Service Job whose pod template carries the `workflows.argoproj.io/workflow` label key.
- Add regression test coverage in `tests/k8s/test_k8s_priority_classes.py` asserting that the rule exists on `roadmap-service-jobs` and that Service Job CronJob templates remain free of that label.
- Update `docs/CLUSTER.md` and `openspec/specs/roadmap-implement-runner/spec.md`.

## Capabilities
- `roadmap-implement-runner`: Refuse the `workflows.argoproj.io/workflow` pod template label key on any Job admitted by `roadmap-service-jobs`.

## Impact
- `k8s/devops/roadmap-service/admissionpolicy.yaml`, `tests/k8s/test_k8s_priority_classes.py`, `docs/CLUSTER.md`, `openspec/specs/roadmap-implement-runner/spec.md`.

## Feasibility
Confirmed against `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/networkpolicy.yaml`, `tests/k8s/test_k8s_priority_classes.py`, and `docs/CLUSTER.md`.

## Existing Tool Considered
Kubernetes `ValidatingAdmissionPolicy` (`covers` verdict per the issue alternatives block) already validates Service Jobs at admission via CEL; adding one rule reuses it with no new tool.
