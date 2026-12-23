# Proposal: #11123

## Why
K8up labels backup pods with `k8upjob: "true"`. ValidatingAdmissionPolicy `roadmap-service-jobs` did not refuse that label, so a Service Job could carry it and gain unintended backup-pod egress where a cluster policy selects `k8upjob`.

## What Changes
Add one CEL validation rule to `k8s/devops/roadmap-service/admissionpolicy.yaml` that refuses the `k8upjob` label on the Job metadata and on its pod template metadata. Add `tests/k8s/test_roadmap_service_jobs_policy_k8upjob.py` to verify refusal and normal admission.

## Capabilities
- `service-job-admission-policy`: refuse the `k8upjob` label on Service Jobs.

## Impact
No effect on legitimate Service Jobs. Any Job or pod template carrying `k8upjob` is refused at admission.

## Feasibility
Confirmed against `k8s/devops/roadmap-service/admissionpolicy.yaml` and existing CEL tests using `celpy`.

## Existing Tool Considered
Uses Kubernetes ValidatingAdmissionPolicy CEL rules already deployed in `roadmap-service-jobs`. No new tool is needed.
