# service-job-admission-policy Specification

## Purpose

Prevent roadmap Service Jobs from carrying the K8up backup pod label `k8upjob`.

## Requirements

### Requirement: Service Jobs refuse the k8upjob label
ValidatingAdmissionPolicy `roadmap-service-jobs` SHALL refuse any Job that carries the label `k8upjob` on `metadata.labels` or on `spec.template.metadata.labels`.

#### Scenario: Job or pod template carries k8upjob
- **WHEN** a Job is submitted with `k8upjob: "true"` on the Job metadata, the pod template metadata, or both
- **THEN** `roadmap-service-jobs` refuses admission with the `k8upjob` rule message

#### Scenario: Normal Service Job carries no k8upjob label
- **WHEN** a standard runner Job is submitted without `k8upjob`
- **THEN** `roadmap-service-jobs` admits it
