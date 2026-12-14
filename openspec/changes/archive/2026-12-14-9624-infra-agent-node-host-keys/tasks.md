# Tasks: #9624

## Implementation

- [x] 1.1 Create `src/devops_cli/infra/host_keys.py` with `write_known_hosts` and add `InfraErrors` messages.
- [x] 1.2 Call `write_known_hosts` in `src/devops_cli/infra/plan.py` and `src/devops_cli/infra/apply.py` before Ansible runs.
- [x] 1.3 Update `_with_infra_key` in `src/devops_cli/k8s/cluster_job.py`, `k8s/devops/workflowtemplate-infra-drift.yaml`, and `k8s/devops/roadmap-service/admissionpolicy.yaml`.
- [x] 1.4 Add `tests/infra/test_host_keys.py` and update infra command and job tests.

## Verification

- [x] 2.1 Run pytest on infra and k8s tests, ruff, mypy, uv-check, bandit-tests, kubeconform, and argo-lint.
