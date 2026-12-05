# Design

## Decisions
- Add one dedicated CEL rule under `roadmap-service-jobs` `spec.validations` in `k8s/devops/roadmap-service/admissionpolicy.yaml` checking `!has(object.spec.template.metadata) || !has(object.spec.template.metadata.labels) || !("workflows.argoproj.io/workflow" in object.spec.template.metadata.labels)` with `reason: Forbidden` and a clear error naming `workflows.argoproj.io/workflow`.
- Placing this as its own validation rule ensures every Job shape (runner, stage, planner-run, and updates) is covered independently of `variables.planner` or `variables.stage` branches and returns a distinct message naming the forbidden key.

## Rejected alternatives
- Adding a second `ValidatingAdmissionPolicy` or Kyverno `ClusterPolicy`: duplicates the ServiceAccount match condition and adds an extra policy resource.
- Checking only static CronJob templates in the gate: misses dynamically constructed Jobs submitted by `roadmap-service` at run time.
