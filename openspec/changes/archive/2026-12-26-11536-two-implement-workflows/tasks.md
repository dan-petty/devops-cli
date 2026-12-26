# Tasks

## 1. The first pod of an implement Workflow waits for the other one

Kind: behavior. Changes: `src/devops_cli/roadmap/implement/implement_deadline.py`, `tests/roadmap/implement/test_roadmap_implement_deadline.py`.

- [x] 1.1 Write `test_the_first_pod_waits_for_the_memory_of_the_other_implement_workflow`. Run the tests of a pod that no job holds back and of a pod that can never start for a first pod too.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/implement/test_roadmap_implement_deadline.py` (1 test fails before task 1.2)
- [x] 1.2 Count a large roadmap pod on any node for a Workflow that has no pod on a node.
  - Verification: `$ uv run pytest -n 0 tests/roadmap/implement/test_roadmap_implement_deadline.py`

## 2. The semaphore has 2 slots

Kind: manifest. Changes: `k8s/devops/configmap-roadmap-limits.yaml`, `k8s/devops/workflowtemplate-roadmap-implement.yaml`, `k8s/devops/workflowtemplate-stage.yaml`, `tests/k8s/test_k8s_cluster_job.py`, `tests/roadmap/implement/test_roadmap_implement_submit.py`, `tests/support/roadmap_implement.py`.

- [x] 2.1 Expect `implement` 2 in `test_the_implement_and_the_stage_workflows_queue_in_lanes_of_two_and_one`, and write `test_two_repositories_run_one_implement_workflow_each_at_one_time`.
  - Verification: `$ uv run pytest -n 0 tests/k8s/test_k8s_cluster_job.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 2.2 Set `implement` to `"2"` and correct the comments of the three manifests.
  - Verification: `$ uv run pre-commit run check-yaml --all-files && uv run pre-commit run kubeconform --all-files --hook-stage manual`

## 3. The documents name 2 slots

Kind: docs. Changes: `docs/CLUSTER.md`, `docs/ROADMAP_WORKFLOW.md`, `docs/adr/0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md`, `src/devops_cli/config/defaults.py` (comment).

- [x] 3.1 Write the 2 slots, the limit of 1 for each repository and the wait of the first pod.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: after the release, `kubectl -n devops get configmap roadmap-limits -o jsonpath='{.data.implement}'` prints `2`, and `kubectl -n devops get workflows` shows 2 implement Workflows of 2 repositories in the phase `Running` when both have a due item.
- Pending an agent: 7 days after the release, and at the latest 14 days after it, no implement Workflow has the annotation `roadmap.devops-cli/unschedulable` because of the other one, and the log of Deployment `roadmap-service` names no stop of the row `implement` for a GitHub limit. Post the result in one comment on #11536.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
