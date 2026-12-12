# Tasks

## 1. The stage builder and the dry run

Kind: behavior. Changes: `src/devops_cli/roadmap/stage/stage_submit.py`, `src/devops_cli/roadmap/implement/implement_submit.py`, `src/devops_cli/k8s/cluster_job_api.py`, `src/devops_cli/exceptions/k8s.py`, `tests/support/fakes/kubernetes.py`.

- [x] 1.1 Write failing tests: `ClusterJobs.create` with `dry_run` sends `dry_run="All"` and the fake makes no Job for it, a create that gets 403 or 422 raises `ClusterJobRefusedError` with the status, a 409 raises `ClusterJobExistsError`, and the body of `stage_job_call` and of `implement_unit` equals the body that `_submit` and `_create` send.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py tests/roadmap/stage/test_roadmap_stage_submit.py tests/roadmap/implement/test_roadmap_implement_submit.py`
- [x] 1.2 Add `ClusterJobRefusedError`, the `dry_run` argument of `ClusterJobs.create`, `stage_job_call` and `implement_unit`, and make `_submit` and `_create` call them.
  - Verification: `$ uv run pytest -n 4 tests/k8s/test_k8s_cluster_job_api.py tests/roadmap/stage/test_roadmap_stage_submit.py tests/roadmap/implement/test_roadmap_implement_submit.py`

## 2. The probe and the gauge

Kind: behavior. Changes: `src/devops_cli/roadmap/job_probe.py`, `src/devops_cli/roadmap/job_launcher.py`, `src/devops_cli/roadmap/stage/stage_submit.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/lang/en/messages.py`.

- [x] 2.1 Write failing tests with `FakeCluster`: one dry-run create for each of the 7 kinds with a body equal to the real submit except `metadata.name`, a 403 for the stage kind sets the gauge of the row `stage` to 1 and the others to 0, a real create that gets 403 sets the gauge of its row and a 409 does not, and a Service poll pause sets no refusal.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_job_probe.py`
- [x] 2.2 Add the probe, the gauge and its log line, and set the gauge from `launch` and from `_submit`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_job_probe.py tests/roadmap/stage/test_roadmap_stage_submit.py`

## 3. The start and the hourly run

Kind: behavior. Changes: `src/devops_cli/server/service.py`.

- [x] 3.1 Write failing tests: the Service runs the probe when it starts its rows while the read of the round hold fails, runs it again after one hour, and logs a probe that cannot reach the API without stopping.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_job_probe.py`
- [x] 3.2 Run the probe from the Service before the workers start, and every hour.
  - Verification: `$ uv run pytest -n 4 tests/server/test_service_job_probe.py`

## 4. The alert

Kind: manifests. Changes: `k8s/devops/monitoring/prometheus-rules-values.yaml`.

- [x] 4.1 Add the critical alert `RoadmapServiceJobCreateRefused` to the group `roadmap-service`.
  - Verification: `$ uv run pytest -n 4 tests/prometheus/test_k8s_monitoring_alerting.py`
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 5. The text corrections

Kind: manifests and documents. Changes: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `docs/CLUSTER.md`, `k8s/README.md`, `src/devops_cli/roadmap/job_launcher.py`.

- [x] 5.1 Change the message of `validations[11]` and wrap the comment lines 16 and 17 of the policy, with no change of a CEL expression, and correct the docstring of `runner_job`.
  - Verification: `$ ! git diff origin/main -U0 -- k8s/devops/roadmap-service/admissionpolicy.yaml | grep -E '^[+-] +(- )?expression:'`
  - Verification: `$ uv run devops k8s lint k8s/devops`
- [x] 5.2 In `docs/CLUSTER.md`, name the three pinned paths, correct the column of the Runner Jobs table to "Secret variables (Secret, key)", replace the manual dry-run step with the probe, the gauge and the alert, and add the alert to the tables of `docs/CLUSTER.md` and `k8s/README.md`.
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 6. The spec

Kind: spec. Changes: `openspec/changes/9493-service-job-create-probe/specs`.

- [x] 6.1 Add the capability `roadmap-service-job-probe`, add the alert requirement, and modify the requirement of `roadmap-stage/job`.
  - Verification: `$ uv run devops openspec validate 9493-service-job-create-probe --strict`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9493-service-job-create-probe -y`.
- Pending an agent: after the merge and the sync of Application `devops`, read the gauge `devops_cli_service_job_create_refused` in Prometheus and the Service log. The gauge must be 0 for each row, and the log must hold one probe line for each Job kind at start. Post the result in one comment on #9493.
- Pending a person: the pull request changes the live admission policy object (text only), so the owner reviews it before the merge.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.
