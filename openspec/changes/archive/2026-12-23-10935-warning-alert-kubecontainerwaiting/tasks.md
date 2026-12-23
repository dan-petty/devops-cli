# Tasks

## 1. Lower the review Job deadline and guard its completion TTL

Kind: behavior. Reads: `src/devops_cli/roadmap/review_row.py`, `src/devops_cli/roadmap/job_launcher.py`, `src/devops_cli/k8s/cluster_job.py`, `k8s/devops/cronjob-runner.yaml`, `tests/roadmap/test_roadmap_review_row.py`. Changes: `src/devops_cli/roadmap/review_row.py`, `tests/roadmap/test_roadmap_review_row.py`.

- [x] 1.1 Write the failing tests first in `tests/roadmap/test_roadmap_review_row.py`. Add a test that builds the review Job with `review_unit` and `runner_job` from `RUNNER_CRONJOB_MANIFEST` (`k8s/devops/cronjob-runner.yaml`) and asserts `job["spec"]["activeDeadlineSeconds"] == REVIEW_JOB_DEADLINE_SECONDS`, `0 < REVIEW_JOB_DEADLINE_SECONDS <= 3300`; it fails on the base because the constant is 3600. Add a test that builds the review Job with `review_unit` and `runner_job` from a CronJob template whose `spec.jobTemplate.spec.ttlSecondsAfterFinished` is 86400 and asserts `job["spec"]["ttlSecondsAfterFinished"] == 86400`. Keep the existing tests unchanged.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_review_row.py` (the deadline test fails before 1.2 and passes after)
- [x] 1.2 In `src/devops_cli/roadmap/steps/review_state.py:33` (moved from `review_row.py`), set `REVIEW_JOB_DEADLINE_SECONDS: Final[int] = 3300` and update the comment above it to say the deadline stays below the 3600-second `KubeContainerWaiting` window. Do not change `k8s/devops/cronjob-runner.yaml`, `src/devops_cli/k8s/cluster_job.py`, `src/devops_cli/roadmap/job_launcher.py`, the admission policy or the alert rule.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_review_row.py`
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/review_row.py tests/roadmap/test_roadmap_review_row.py`
  - Verification: `$ uv run mypy src/devops_cli/roadmap/review_row.py`

## 2. Integration checks

Kind: other. Reads: `openspec/changes/10935-warning-alert-kubecontainerwaiting/.openspec.yaml`. Changes: none.

- [x] 2.1 Run the targeted tests, the manifest TTL check, the repository lint target, and the strict OpenSpec validation.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_review_row.py`
  - Verification: `$ uv run devops kustomize build k8s/devops | yq -e 'select(.kind == "CronJob" and .metadata.name == "devops-cli-runner") | select(.spec.jobTemplate.spec.ttlSecondsAfterFinished == 86400)'`
  - Verification: `$ make lint`
  - Verification: `$ openspec validate 10935-warning-alert-kubecontainerwaiting --strict`

## Workflow follow-up

- Archive the change with `uv run devops openspec archive 10935-warning-alert-kubecontainerwaiting` after every task is ticked and the checks pass.
- Pending an agent: after the release that holds this change is deployed, wait until a review Job `review-<pull>-<head>` created after the release has ended, at the earliest 1 hour after the release and at the latest 7 days after the release (within the Prometheus data retention window), run `kubectl -n devops get pods -l job-name=review-<pull>-<head> -o jsonpath='{.items[*].status.containerStatuses[*].state.waiting.reason}'` and `uv run devops prometheus query 'ALERTS{alertname="KubeContainerWaiting",namespace="devops",pod=~"review-.*"}'`; post in one comment on #10935 that the kubectl command printed no waiting reason for the review pod and the alert query returned no series for a review pod.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
