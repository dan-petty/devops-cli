# Proposal: #7713

## Why
The ValidatingAdmissionPolicy `roadmap-service-jobs` (`k8s/devops/roadmap-service/admissionpolicy.yaml`) checks `has(v.emptyDir.sizeLimit)` in `spec.validations[14].expression`. Because `EmptyDirVolumeSource.sizeLimit` references `Quantity` (`oneOf`), Kubernetes CEL drops `sizeLimit` and reports `undefined field 'sizeLimit'` in `status.typeChecking.expressionWarnings`. Closes #7713.

## What Changes
- Remove `has(v.emptyDir.sizeLimit)` from the volume validation rule in `k8s/devops/roadmap-service/admissionpolicy.yaml` and document that `cronjob-planner-run.yaml` sets the `512Mi` `sizeLimit` directly.
- Add `check_a_planner_job_without_emptydir_sizelimit_passes` to `tests/gate/k8s_checks/job_admission_policy.py` verifying that planner Jobs with `tmp`/`home` `emptyDir` volumes without `sizeLimit` are admitted and no rule expression references `sizeLimit`.

## Capabilities
- `k8s-job-policy-sizelimit` (added): remove `EmptyDirVolumeSource.sizeLimit` from `roadmap-service-jobs` CEL expressions so policy type checking passes without warnings.

## Impact
- `roadmap-service-jobs` stops emitting `undefined field 'sizeLimit'` in `status.typeChecking.expressionWarnings` while `cronjob-planner-run.yaml` retains its `512Mi` `emptyDir.sizeLimit`.
- Rollback: `git revert`.

## Feasibility
- Confirmed at `k8s/devops/roadmap-service/admissionpolicy.yaml:218` (`(!variables.planner || has(v.emptyDir.sizeLimit))`) and verified `k8s/devops/roadmap-service/cronjob-planner-run.yaml:107,110` sets `sizeLimit: 512Mi`.

## Existing Tool Considered
- No open tool rewrites ValidatingAdmissionPolicy CEL for the Kubernetes `oneOf` field drop (`cel-go` only evaluates CEL). The fix deletes one unsupported CEL clause in the existing YAML manifest.
