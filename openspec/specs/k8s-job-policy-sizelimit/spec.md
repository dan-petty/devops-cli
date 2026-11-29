# k8s-job-policy-sizelimit Specification

## Purpose

Removes the unsupported `EmptyDirVolumeSource.sizeLimit` field reference from the `roadmap-service-jobs` ValidatingAdmissionPolicy CEL expression so Kubernetes API server type checking reports no warnings.

## Requirements

### Requirement: Planner volume rule has no sizeLimit check
The `roadmap-service-jobs` ValidatingAdmissionPolicy SHALL reference no `sizeLimit` field in its validation expressions and SHALL admit a planner Job whose `tmp` and `home` `emptyDir` volumes omit `sizeLimit`.

#### Scenario: Planner Job without sizeLimit is admitted
- **WHEN** `tests/gate/k8s_checks/job_admission_policy.py` evaluates `roadmap-service-jobs` against a planner Job without `emptyDir.sizeLimit`
- **THEN** the policy admits the Job with no refusals and no validation expression contains `sizeLimit`

### Requirement: Kubernetes manifest checks pass
The updated `k8s/devops/roadmap-service/admissionpolicy.yaml` SHALL pass the `k8s` CI gate row.

#### Scenario: Kubernetes gate passes
- **WHEN** `uv run devops ci --check --only k8s` runs
- **THEN** the command exits 0 with no manifest or CEL admission failure
