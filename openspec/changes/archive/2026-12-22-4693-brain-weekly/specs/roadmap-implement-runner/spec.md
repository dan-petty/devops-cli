## ADDED Requirements

### Requirement: Non-stage Service Job refuses component roadmap-brain
The pod label rule of `k8s/devops/roadmap-service/admissionpolicy.yaml` SHALL refuse `app.kubernetes.io/component: roadmap-brain` on a non-stage Service Job, and its message SHALL name `roadmap-brain`.

#### Scenario: A non-stage Job with component roadmap-brain
- **WHEN** A non-stage Job created by `system:serviceaccount:devops:roadmap-service` sets `app.kubernetes.io/name: devops-cli-job` and `app.kubernetes.io/component: roadmap-brain`.
- **THEN** The admission policy refuses the Job and the message names `roadmap-brain`.
