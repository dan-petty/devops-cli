# Design

## Decisions
Add a targeted CEL rule matching the existing `workflows.argoproj.io/workflow` rule style in `roadmap-service-jobs`. Refuse `k8upjob` on both `object.metadata.labels` and `object.spec.template.metadata.labels`.

## Rejected alternatives
A strict allow-list of all labels across every Job and Workflow template would risk breaking future Argo, Kubernetes, or runner labels in this issue. That broader hardening can be evaluated separately.
