# Tasks

## 1. The code and its tests

Kind: refactor. Changes: `src/devops_cli/server/`, `src/devops_cli/roadmap/`, `src/devops_cli/commands/`, `src/devops_cli/config/`, `src/devops_cli/lang/en/`, `src/devops_cli/telemetry/instruments.py`, `src/devops_cli/k8s/lease.py`, `tests/`.

- [x] 1.1 Delete the poll remnants, the Lease, the start gate, the drain and the orphan check with their tests.
  - Verification: `$ git grep -n -e 'IdleRepos' -e 'self.idle' -e 'repository_is_idle' -e 'round_loop' -e '_last_poll' -e 'repo_tick_due' -e 'round_interval_minutes' -e 'reread_item' -e 'WorkerRound' -e 'lane_snapshot_dirs' -e 'LeaseHolder' -- src/ tests/` finds no match.
- [x] 1.2 Delete the settings `service.lanes` and `roadmap.metrics.interval_minutes`.
  - Verification: `$ git grep -n -e 'RoadmapMetricsConfig' -e 'DEFAULT_ROADMAP_METRICS_INTERVAL_MINUTES' -- src/ k8s/ docs/` finds no match.
- [x] 1.3 Delete the label `lane` and the step `idle_check`.
  - Verification: `$ uv run pytest tests/telemetry/test_roadmap_row_seconds.py tests/roadmap/test_roadmap_service_idle.py`
- [x] 1.4 Run the tests of the Service, the sweep and the due rounds.
  - Verification: `$ uv run pytest tests/server tests/roadmap tests/github tests/config tests/commands`

## 2. The manifests

Kind: config. Changes: `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml`, `k8s/devops/monitoring/prometheus-rules-values.yaml`, `k8s/devops/roadmap-service/deployment.yaml`, `k8s/devops/cronworkflow-roadmap-metrics.yaml`, `k8s/devops/cronjob-valkey-roadmap-check.yaml`.

- [x] 2.1 Delete the metrics section, the alert `RoadmapServiceStartGateHeld` and the comments on the lanes.
  - Verification: `$ uv run pytest tests/prometheus tests/k8s`

## 3. The documents and the specs

Kind: docs. Changes: `docs/`, `k8s/README.md`, `CONTEXT.md`, `openspec/`.

- [x] 3.1 Describe the router and the Workflows, and set ADR 0068 to `deprecated`.
  - Verification: `$ uv run devops docs check`
- [x] 3.2 Remove or change each requirement that names the lanes, the Lease, the poll loop or the start gate.
  - Verification: `$ uv run devops openspec validate --all --strict`

- Pending an agent: after the release that holds this change, and at most 14 days later, run each read-only command of the Service section of `docs/CLUSTER.md` against the cluster. Each command ends with status 0.
- Pending a person: review the diff in tuicr (`tuicr -r <base>..HEAD`).
