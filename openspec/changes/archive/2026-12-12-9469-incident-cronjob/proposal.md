# Proposal: #9469

## Why

The critical alert `ValkeyRoadmapSentinelMissing` fired from 2026-12-11T04:32Z for about 18 hours, and no job opened an incident issue (#9469). The SRE guideline asks for one incident issue when a critical alert fires for 30 minutes or more (`docs/guidelines/sre.md`, trigger 3, rule SRE6).

The responder runs inside the component that failed. The rows `incident` and `incident_cluster` are rows of the lane rounds of the roadmap Service (`src/devops_cli/roadmap/run.py:1408-1420`). `round_hold` stops each round when `valkey-roadmap` holds no `roadmap:v1:sentinel` (`src/devops_cli/roadmap/shared_state.py:188`). So the outage of the store also stopped the row that reads Alertmanager. From 04:30Z to 22:47Z on 2026-12-11, `devops_cli_service_jobs_total{row=~"incident.*"}` did not increase.

## What Changes

1. A new step, `devops roadmap step incident`, evaluates the Alertmanager triggers of the cluster and files or comments on the incident issue of each signal in the first repository of `service.repos`. It writes only in mode `on` with `--confirm`, else it plans. It reads no key of `valkey-roadmap` and installs no shared request window.
2. A plain CronJob `roadmap-incident` (`k8s/devops/cronjob-roadmap-incident.yaml`) runs the step every 10 minutes, outside the Service. It takes the App key through `secretKeyRef` only, and it has no model key, no `valkey-client` label and no ServiceAccount token.
3. A NetworkPolicy `roadmap-incident-egress` lets the pods of the CronJob reach Alertmanager in namespace `monitoring` on TCP 9093, and nothing more. The perimeter policy already gives DNS, OTLP and public HTTPS.
4. The Service loses the row `incident_cluster` and its adapter. The row `incident`, with the triggers of each repository, stays. No Service code reads Alertmanager after the change, so the egress rule of the Service to TCP 9093 goes away.
5. A new setting, `roadmap.incident.commander`, holds a GitHub login, with no default. `raise_incident_alarm` assigns this login when it opens an incident issue, so GitHub notifies the owner on a path that is not the chat channel. When GitHub cannot assign the login, the issue opens with no assignee, and the job logs a warning. `k8s/devops/configmap.yaml` sets it to the owner login.
6. ADR 0069 amends ADR 0047: the step leaves the Service pod, and its requests do not count in the shared budget.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-incident`: the step and the CronJob replace the row `incident_cluster`, and a new incident issue gets the commander as its assignee.
- `roadmap-service-lanes`: the due table holds no row `incident_cluster`.
- `metric-instruments`: the due table has 18 rows, so one repository adds at most 54 series of `devops_cli_roadmap_row_seconds`.

## Impact

- `src/devops_cli/roadmap/steps/incident.py` (new), `src/devops_cli/commands/roadmap_step_incident.py` (new), `src/devops_cli/commands/roadmap_step.py` and `src/devops_cli/lang/en/help.py`: the step and its command.
- `src/devops_cli/roadmap/incident.py` and `src/devops_cli/github/client.py`: the assignee of a new incident issue.
- `src/devops_cli/config/settings.py`: the setting `roadmap.incident.commander`.
- `src/devops_cli/telemetry/instruments.py`: the count of rows and series of `devops_cli_roadmap_row_seconds`.
- `src/devops_cli/roadmap/run.py`: the row `incident_cluster`, its adapter, its entry in `build_stub_table` and the docstrings go away.
- `k8s/devops/cronjob-roadmap-incident.yaml` (new), `k8s/devops/networkpolicy-roadmap-incident.yaml` (new), `k8s/devops/kustomization.yaml`, `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml` and `k8s/devops/roadmap-service/networkpolicy-egress.yaml`.
- `docs/adr/0069-the-incident-step-runs-outside-the-service-rounds.md` (new) and the Status History of ADR 0047.
- `docs/CLUSTER.md`, `k8s/README.md` and the generated documents.
- The series `devops_cli_service_jobs_total{row="incident_cluster"}` stops on purpose. The liveness signals of the CronJob are `kube_cronjob_status_last_successful_time` and the alert `KubeJobFailed`.
- The Service starts one fewer lane for each repository.

## Acceptance Criteria

- `uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py` passes. A run with a firing critical alert, with `valkey-roadmap` that holds no sentinel, opens the incident issue, sends no command to the store and leaves no request gate.
- `uv run pytest -n 4 tests/roadmap/test_roadmap_incident.py` passes. A new incident issue holds the commander as its assignee, and the due table holds the row `incident` and no row `incident_cluster`.
- `kubectl --context homelab-k3s apply --dry-run=server` accepts the CronJob and the NetworkPolicy of `kustomize build k8s/devops`.

## Feasibility

Each premise holds in the tree of this plan (probes of 2026-12-12):

- `src/devops_cli/roadmap/run.py:1272-1295` holds `_run_incident_cluster_adapter`, which calls `run_incident_job` with `include_repo_triggers=False` for `service.repos[0]` only.
- `src/devops_cli/roadmap/incident.py:568-647` holds `run_incident_job`. It reads no Valkey key and calls no `install_shared_windows`. `rg -n "install_shared_windows|roadmap_state_tier" src/devops_cli/roadmap/incident.py src/devops_cli/roadmap/stores/job_comments.py` finds nothing.
- `devops roadmap step` has no step `incident` today (`src/devops_cli/commands/roadmap_step.py`).
- After the change, `fetch_alertmanager_state` has one caller path, `run_incident_job` with `include_global_triggers=True`, and only the step uses it. The row `incident` sets `include_global_triggers=False`. `rg -n -i alertmanager src` finds no other reader of the Alertmanager API.
- The live overrides ConfigMap holds no key under `roadmap.incident` and no `service.lanes`, so no live key names the removed row and no settings key is removed.
- `uv run python -c "from devops_cli.roadmap.run import NO_MODEL_ROWS, DEFAULT_DUE_TABLE; print(len(NO_MODEL_ROWS), len(DEFAULT_DUE_TABLE))"` prints `16 19`, so the change makes them 15 and 18.
- GitHub's "Create an issue" API takes `assignees`, a list of logins. It refuses the issue with HTTP 422 when it cannot assign a login, so the job first reads `GET /repos/{repo}/assignees/{login}`. It drops the assignees with no error only when the caller has no push access.

## Existing Tool Considered

The alternatives check of 2026-12-11 records `partly`: keephq/keep receives Alertmanager webhooks in a service of its own and can run a workflow that opens an issue. It does not hold the incident rules, the class markers or the deduplication of this repository, and it adds a service, a database and a credential to the cluster. A Kubernetes CronJob is the standard scheduler of the cluster, and `run_incident_job` already holds the rules.

Cost to build: about 60k tokens and half a day. Cost to keep: one step module of about 150 lines, one command adapter, one CronJob and one NetworkPolicy.
