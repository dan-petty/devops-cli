# Tasks

## 1. The pod `agent` finds room on the node of `prepare`

Kind: manifest. Changes: `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `tests/k8s/test_k8s_cluster_job.py`.

- [x] 1.1 Write `test_the_prepare_pod_of_an_implement_workflow_asks_for_the_room_of_the_agent_pod`, which compares the requests of the two pods with their sidecars.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_cluster_job.py -k prepare_pod` (fails on the base)
- [x] 1.2 Give `prepare` 4050m CPU and 9280Mi as request and limit.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_cluster_job.py -k prepare_pod`

## 2. The default runner size follows the measurement

Kind: manifest. Changes: `k8s/devops/runner-sizes/base/cronjob-runner.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/roadmap-service/admissionpolicy.yaml`, `k8s/devops/configmap-roadmap-limits.yaml`, `tests/k8s/`, `tests/roadmap/implement/test_roadmap_implement_size.py`.

- [x] 2.1 Change the expected size in the tests to 4 CPU with 9Gi, and add 9Gi to the memory values of the size rule test. Write `test_the_agent_of_an_implement_workflow_has_the_size_of_the_default_runner`, which compares the two templates.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_roadmap_service_jobs_policy_size.py tests/roadmap/implement/test_roadmap_implement_size.py` (fails on the base)
- [x] 2.2 Set 9Gi in the two templates and in the size rule and the message of the policy.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_roadmap_service_jobs_policy_size.py tests/roadmap/implement/test_roadmap_implement_size.py tests/k8s/test_k8s_cluster_job.py`

## 3. The documents name the measurement

Kind: docs. Changes: `docs/CLUSTER.md`, `k8s/README.md`, `src/devops_cli/roadmap/implement/implement_size.py` (docstring).

- [x] 3.1 Write the new measurement, the reason for the request of `prepare` and the result of a run that needs more memory.
  - Verification: `$ uv run devops docs check`
