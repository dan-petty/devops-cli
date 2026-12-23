# Tasks

## 1. Behavior

- [x] 1.1 Add failing CEL policy tests verifying `k8upjob` is refused on Job and pod template labels
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_roadmap_service_jobs_policy_k8upjob.py`
- [x] 1.2 Add CEL rule refusing `k8upjob` to `k8s/devops/roadmap-service/admissionpolicy.yaml`
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_roadmap_service_jobs_policy_k8upjob.py tests/k8s/test_roadmap_service_jobs_policy_component.py`

## 2. Documents

- [x] 2.1 Verify comment above the new rule documents the backup label guard
  - Verification: `$ uv run devops docs check`
