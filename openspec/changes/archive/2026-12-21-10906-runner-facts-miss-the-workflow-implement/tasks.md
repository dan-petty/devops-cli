# Tasks

## 1. Behavior

Kind: behavior.

Reads: `src/devops_cli/roadmap/project_review/catalog.yaml`,
`tests/roadmap/project_review/test_review_catalog.py`.

Changes: `tests/roadmap/project_review/test_review_catalog.py`,
`src/devops_cli/roadmap/project_review/catalog.yaml`.

- [x] 1.1 Write the failing tests in `tests/roadmap/project_review/test_review_catalog.py`: replace
  `test_the_runner_jobs_started_are_the_implement_jobs_of_the_repository_that_start_in_the_window`
  with Workflow pod cases (three step pods of one Workflow count once; a Workflow started before
  the window does not count; a Workflow of another repository and a stage Workflow do not count;
  only an old Workflow gives no series); replace
  `test_the_runner_pod_facts_read_the_pods_of_the_repository` with Workflow pod cases for the
  containers `main`, `wait` and `gateway-proxy`, a larger Workflow pod of another repository that
  does not count, and containers `agent` and `runner` that give no series; add a test of the
  `runner_jobs` disagreement that its left fact is `prometheus.implement_runner_jobs`, its right
  fact is `prometheus.runner_jobs_started`, and both queries give 1 over one Service report and
  one implement Workflow with three step pods in the window; update `RUNNER_WORKLOADS` to match
  `kube_pod_start_time` and `label_workflows_argoproj_io_workflow`. Run the file on the base and
  confirm the new runner cases fail.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py -p no:randomly`
- [x] 1.2 Update `src/devops_cli/roadmap/project_review/catalog.yaml`:
  `prometheus.runner_jobs_started` counts the implement Workflows of the repository whose first
  pod started in the window, by the Workflow pod label and repository labels in
  `kube_pod_labels`, counts each Workflow once, changes its base to the Workflow pod label
  `kube_pod_labels` selector, changes `not_before` to `2026-12-08T22:50:00Z`, and updates its
  definition; `prometheus.runner_memory_p90` and `prometheus.runner_cpu_max` read the containers
  `main`, `wait` and `gateway-proxy` of the implement Workflow pods of the repository, keep the
  `kube_pod_labels` join on `{owner_label}` and `{repo_label}`, and update their definitions; the
  `runner_jobs` disagreement definition names one count for each implement Workflow and the
  `2026-12-08T22:50:00Z` first time. Use the query shapes and reasons in `design.md`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_catalog.py -p no:randomly`

## 2. Validation

Kind: other.

Reads: the changed files. Changes: none.

- [x] 2.1 Run the project review tests, the repository lint target and the strict OpenSpec
  validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10906-runner-facts-miss-the-workflow-implement --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request:
  `uv run devops openspec archive 10906-runner-facts-miss-the-workflow-implement`.
- Pending an agent: after the release that holds this change is deployed, run
  `uv run devops roadmap review run --last 7d --repo dan-petty/devops-cli --json`, and post in one
  comment on #10906 the values of `prometheus.runner_jobs_started`,
  `prometheus.runner_memory_p90`, `prometheus.runner_cpu_max` and
  `prometheus.implement_runner_jobs`: the three runner facts are `ok` with numbers and not
  `skipped`, and the review lists no `runner_jobs` disagreement.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
