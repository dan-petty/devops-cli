# Tasks

## 1. Behavior

- [x] 1.1 Add failing gate check for planner `emptyDir` without `sizeLimit` and absence of `sizeLimit` in `roadmap-service-jobs` in `tests/gate/k8s_checks/job_admission_policy.py`
  - Verification: `$ uv run devops ci --check --no-cache --only k8s`
- [x] 1.2 Remove `has(v.emptyDir.sizeLimit)` and document `cronjob-planner-run.yaml` `512Mi` limit in `k8s/devops/roadmap-service/admissionpolicy.yaml`
  - Verification: `$ uv run devops ci --check --no-cache --only k8s`

## 2. Documents

- [x] 2.1 Archive the OpenSpec change and verify CI gates pass
  - Verification: `$ uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree,constructs,k8s`
