# Tasks

## 1. Behavior: a Sloth page alert files an incident with the event guard

- [x] 1.1 Write failing tests in `tests/commands/test_roadmap_step_incident.py`: a page alert with 20 events opens one issue, 1 event opens none, a young page alert and a ticket alert read nothing, a failed count files the other signals and exits 1, and the dry run names the read.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py`
- [x] 1.2 Add `evaluate_sloth_page_triggers` to `src/devops_cli/roadmap/incident.py`, the option `--slo-dir` to the step, and the planned read to the dry run, and regenerate `docs/commands/roadmap.md`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_step_incident.py tests/roadmap/test_roadmap_incident.py`

## 2. Manifests

- [x] 2.1 Add ConfigMap `devops-cli-slo-specs`, mount it in CronJob `roadmap-incident`, set `DEVOPS_CLI_PROMETHEUS_URL`, and admit TCP 9090 in `roadmap-incident-egress`.
  - Verification: `$ uv run devops k8s lint k8s/devops`

## 3. Documents

- [x] 3.1 Update `docs/guidelines/sre.md`, `docs/CLUSTER.md`, `k8s/README.md` and the status history of ADR 0069.
  - Verification: `$ uv run devops docs check`

## Post-merge checks

- Pending an agent: admit the pods of `roadmap-incident` on TCP 9090 in `k8s/monitoring/networkpolicy.yaml` of dan-petty/homelab, before the release reaches the cluster.
- Pending an agent: after the release, run `kubectl -n devops create job --from=cronjob/roadmap-incident roadmap-incident-10320` and `kubectl -n devops logs job/roadmap-incident-10320`, and post the JSON line on #10320.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
