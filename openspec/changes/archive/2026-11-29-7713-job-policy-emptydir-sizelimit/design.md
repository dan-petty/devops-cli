# Design

## Decisions
- Remove `(!variables.planner || has(v.emptyDir.sizeLimit))` from the pod volume CEL expression in `k8s/devops/roadmap-service/admissionpolicy.yaml` while preserving the `tmp` and `home` `emptyDir` checks. Add a YAML comment noting that `cronjob-planner-run.yaml` enforces the `512Mi` `emptyDir.sizeLimit` because Kubernetes CEL schema conversion drops `EmptyDirVolumeSource.sizeLimit` (`Quantity` uses `oneOf`).
- Add a gate check `check_a_planner_job_without_emptydir_sizelimit_passes` in `tests/gate/k8s_checks/job_admission_policy.py` proving both that a planner Job without `sizeLimit` is admitted and that no `roadmap-service-jobs` CEL validation references `sizeLimit`.

## Rejected alternatives
- Leaving `has(v.emptyDir.sizeLimit)` in the expression keeps `status.typeChecking.expressionWarnings` non-empty.
- Writing a custom runtime controller or webhook to check `emptyDir.sizeLimit` adds operational code when the template already defines fixed `512Mi` bounds.
