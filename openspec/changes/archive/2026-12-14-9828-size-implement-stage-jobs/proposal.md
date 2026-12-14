## Why

The implement and stage agent containers peaked at 15,438 MiB (94 % of 16Gi) and 13.52 GiB (84 % of 16Gi) over 7 days to 2026-12-14. Neither met the 80 % room of T1 in `docs/guidelines/kubernetes.md`, and `workflowtemplate-stage.yaml` set a 16Gi limit above its 12Gi request.

## What Changes

- Set the first row of `RUNNER_SIZES` (`_LARGE`) to 4 CPU and 23Gi request and limit with the measured 15,438 MiB peak.
- Set `workflowtemplate-roadmap-implement.yaml` `agent` container memory request and limit to 23Gi.
- Set `workflowtemplate-stage.yaml` `agent` container memory request and limit to 21Gi (limit equal to request).
- Update ValidatingAdmissionPolicy `roadmap-service-jobs` to admit `["4", "23Gi"]` instead of `["4", "16Gi"]` and keep no stage Job rule.
- Update size, policy, and fix-checks tests, `docs/CLUSTER.md`, `docs/guidelines/kubernetes.md`, and living specs.

## Capabilities

### Modified Capabilities
- `roadmap-implement-job/runner-job`: First row of `RUNNER_SIZES` moves from 16Gi to 23Gi with measured 15,438 MiB peak and no T1 exception.
- `roadmap-fix-checks`: Fix-checks Job carries 4 CPU and 23Gi as request and limit.
- `roadmap-stage/job`: Stage WorkflowTemplate `agent` sets 21Gi request and limit.

## Impact

- `src/devops_cli/roadmap/implement/implement_size.py`
- `k8s/devops/workflowtemplate-roadmap-implement.yaml`
- `k8s/devops/workflowtemplate-stage.yaml`
- `k8s/devops/roadmap-service/admissionpolicy.yaml`
- `tests/roadmap/implement/test_roadmap_implement_size.py`
- `tests/k8s/test_roadmap_service_jobs_policy_size.py`
- `tests/k8s/test_k8s_cluster_job.py`
- `tests/roadmap/test_roadmap_fix_checks_row.py`
- `docs/CLUSTER.md`, `docs/guidelines/kubernetes.md`
