# Tasks

## 1. Draw the syncs and the critical alerts in the SRE template

kind: behavior

Reads: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`. Changes: `src/devops_cli/grafana/service_dashboard.py`, `tests/grafana/test_service_dashboard.py`.

- [x] 1.1 Add `test_the_annotations_draw_the_syncs_and_the_critical_alerts` to `tests/grafana/test_service_dashboard.py` for a spec with and without variables
  - Verification: `$ uv run devops ci test tests/grafana/test_service_dashboard.py -k annotation` fails on the base
- [x] 1.2 Add `_Annotation`, `_ANNOTATIONS` and `_annotation` to `service_dashboard.py`, and set `built["annotations"]` from them before the early return
  - Verification: `$ uv run devops ci test tests/grafana/test_service_dashboard.py` passes

## 2. Put the same queries in the dashboard of the devops CLI

kind: manifest

Reads: `k8s/devops/dashboards/devops-cli.json`. Changes: `k8s/devops/dashboards/devops-cli.json`.

- [x] 2.1 Write the two queries of `_ANNOTATIONS` into `annotations.list` of `devops-cli.json`
  - Verification: `$ uv run devops grafana dashboards lint k8s/devops/dashboards/` reports no new defect

## 3. Record the hover-only gap

kind: documents

Reads: `docs/DESIGN.md`. Changes: `docs/DESIGN.md`.

- [x] 3.1 State in the Grafana row of `docs/DESIGN.md` that Grafana shows the annotation text only on hover, against C8 and C11
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- dan-petty/homelab#296 bumps the builder release and rebuilds the service dashboards after the release of this change.
- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
