# Tasks

## 1. A failed Alertmanager read raises `ServiceRequestError`

Kind: behavior. Reads: `src/devops_cli/roadmap/incident.py`, `src/devops_cli/roadmap/project_review/sre.py`, `src/devops_cli/http/retry.py`. Changes: `src/devops_cli/roadmap/incident.py`, `tests/roadmap/test_roadmap_incident.py`, `tests/roadmap/project_review/test_review_sre.py`.

- [x] 1.1 Write the failing test of the two fetch functions: a refused connection and a 503 reply of `/api/v2/alerts` or `/api/v2/silences` raise `ServiceRequestError` with the code `SERVICE_REQUEST_ERROR`, exit status 1, the service `Alertmanager`, 1 attempt in the message, and the setting `roadmap.incident.alertmanager_url` in the message of the refused connection.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k alertmanager_read_that_fails` fails on `origin/main` with the raw `httpx2.ConnectError` and `httpx2.HTTPStatusError`.
- [x] 1.2 Write the failing test of the review: with a refused connection or a 503 reply of Alertmanager, `evaluate_sre` returns a `SilenceReadFact` with status `error` and a reason that starts with `Alertmanager failed after 1 attempt`, sends one request to Alertmanager and still triggers the critical alert.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_sre.py -k does_not_answer` fails on `origin/main` with the raw `httpx2` errors.
- [x] 1.3 Send each GET of `fetch_alertmanager_silences` and `fetch_alertmanager_state` through one helper that maps each `httpx2.HTTPError` to `ServiceRequestError` with `service_error`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py tests/roadmap/project_review/test_review_sre.py tests/commands/test_roadmap_step_incident.py`
- [x] 1.4 Check the types and the style of the changed files.
  - Verification: `$ uv run ruff check src/devops_cli/roadmap/incident.py tests/roadmap/test_roadmap_incident.py tests/roadmap/project_review/test_review_sre.py && uv run mypy src/devops_cli/roadmap/incident.py`

## 2. Egress of `project-review` to Alertmanager

Kind: other. Reads: `k8s/devops/networkpolicy-project-review.yaml`, `k8s/devops/networkpolicy-roadmap-incident.yaml`. Changes: `k8s/devops/networkpolicy-project-review.yaml`, `tests/roadmap/project_review/test_review_due.py`.

- [ ] 2.1 Add the egress rule to namespace `monitoring`, pods `app.kubernetes.io/name: alertmanager`, TCP 9093, and name it in the header comment of the file.
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [ ] 2.2 Check the schema of the rendered manifests.
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`
- [ ] 2.3 Delete the assertion of the ports of the policy in `test_project_review_manifests_match_contract`, because a test asserts no value of a manifest.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/project_review/test_review_due.py`

## 3. Documents

Kind: other. Reads: `docs/CLUSTER.md`. Changes: `docs/CLUSTER.md`.

- [ ] 3.1 Name the egress to Alertmanager on TCP 9093 in the sentence of `docs/CLUSTER.md` about NetworkPolicy `project-review`, and say that the review records a silence read that fails as `error` and goes on.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- The ingress rule for the `project-review` pods on TCP 9093 is a change of `k8s/monitoring/networkpolicy.yaml` in dan-petty/homelab. Follow-up issue: dan-petty/homelab#1541.
- Pending an agent: at the earliest 1 hour after the Argo CD sync of Application `devops` with this change, and at the latest 7 days after that sync, run `kubectl -n devops get workflows -l workflows.argoproj.io/cron-workflow=project-review --sort-by=.metadata.creationTimestamp -o custom-columns=NAME:.metadata.name,PHASE:.status.phase`. The newest Workflows that started after the sync must show the phase `Succeeded`. Then, at least 2 hours after the first `Succeeded` run, run `devops prometheus query 'ALERTS{alertname=~"ArgoWorkflowFailed|KubePodPhaseFailed",namespace="devops",alertstate="firing"}'`. It must return no series. The review agent posts the two results in one comment on #10054, and one comment on #10172 that names the same result.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
