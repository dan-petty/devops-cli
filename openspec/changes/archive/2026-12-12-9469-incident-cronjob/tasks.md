# Tasks

## 1. The commander is the assignee of a new incident issue (behavior)

- [x] 1.1 Write the failing tests in `tests/roadmap/test_roadmap_incident.py`: a new incident issue holds the login of `roadmap.incident.commander` in `assignees`, a repeat comment assigns nobody, an issue with no commander sends no `assignees`, and the settings load refuses a login that is not one name segment.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k commander`
- [x] 1.2 Add `roadmap.incident.commander` to `RoadmapIncidentConfig`, `assignees` to `GitHubClient.create_issue` and to `raise_incident_alarm`, and give the commander from `run_incident_job`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py`

## 2. The incident step runs with no shared state (behavior)

- [x] 2.1 Write the failing tests in `tests/commands/test_roadmap_step_incident.py`: with `valkey-roadmap` that holds no sentinel and a firing critical alert, `devops roadmap step incident --confirm` opens the incident issue in the first repository of `service.repos`, sends no command to the store and leaves no request gate; a run with no signal sends no GitHub request; mode `on` without `--confirm` writes nothing; `--dry-run` sends no request; a refused Alertmanager read, or one with no answer, exits 1; the step evaluates no repository trigger.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py`
- [x] 2.2 Add `src/devops_cli/roadmap/steps/incident.py` and `src/devops_cli/commands/roadmap_step_incident.py`, register the step in `src/devops_cli/commands/roadmap_step.py`, add its help texts, and regenerate the documents.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py tests/commands/test_roadmap_step.py`

## 3. The Service loses the row `incident_cluster` (behavior)

- [x] 3.1 Write the failing test `test_due_table_holds_incident_and_no_incident_cluster_row` in `tests/roadmap/test_roadmap_incident.py`, and delete the tests of the row `incident_cluster` that the step tests replace.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py -k due_table`
- [x] 3.2 Delete the row `incident_cluster`, `_run_incident_cluster_adapter` and the entry of `build_stub_table` from `src/devops_cli/roadmap/run.py`, fix the docstrings, and delete the row from the row lists of the tests.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py tests/roadmap/test_roadmap_run_row_cadence.py tests/roadmap/test_roadmap_run_job_rows.py tests/roadmap/test_roadmap_run_lanes.py tests/roadmap/test_roadmap_status_rows.py tests/roadmap/test_roadmap_run_due_table.py`

## 4. The CronJob and its NetworkPolicy (manifest)

- [x] 4.1 Add `k8s/devops/cronjob-roadmap-incident.yaml` and `k8s/devops/networkpolicy-roadmap-incident.yaml` to the kustomization, set `roadmap.incident.commander` in `k8s/devops/configmap.yaml`, delete the rule to TCP 9093 from `k8s/devops/roadmap-service/networkpolicy-egress.yaml`, and fix the comments of the two ConfigMaps.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 5. The decision record and the documents (documents)

- [x] 5.1 Write ADR 0069, add the Status History line and `amended-by` of ADR 0047, update the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`, and fix `docs/CLUSTER.md` and `k8s/README.md`.
  - Verification: `$ uv run pytest -n 4 tests/invariants/test_adr_records.py`
- [x] 5.2 Regenerate the documents and check them.
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending an agent: merge the dan-petty/homelab pull request that adds the ingress peer of `app.kubernetes.io/name=roadmap-incident` from namespace `devops` on TCP 9093 before this pull request is pushed.
- Pending an agent: after the release reaches the cluster, run `kubectl --context homelab-k3s -n devops get cronjob roadmap-incident -o jsonpath='{.status.lastSuccessfulTime}'` and `kubectl --context homelab-k3s -n devops logs job/<last job>`, and post the time, the JSON result line and the assignee of a new incident issue in one comment on the item: the time within the last 20 minutes, a result with `mode` `on`, and the login of `roadmap.incident.commander` as the assignee of the next incident issue that opens (#9532).
- Pending an agent: after the release is live, file a dan-petty/homelab item that removes the Alertmanager ingress peer of `roadmap-service`.
- Pending an agent: file a devops-cli item that proposes a `ROW_TOKEN_PERMISSIONS` set for the incident step (issues write, contents and metadata read); a new set needs an owner approval.
- Pending a person: make sure that a GitHub "assigned" notification reaches a device (mail or GitHub Mobile).
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
