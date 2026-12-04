# Tasks

## 1. Images

Kind: other.

- [x] 1.1 Run the orphan check of the smoke action for each image with an entrypoint.
  - Verification: `$ uv run devops ci --check --only actionlint,zizmor`
- [x] 1.2 Install `tini` in stage `service-deps`, and start `devops` under it in the stages `service` and `mcp-server`.
  - Verification: `$ docker run --rm --entrypoint tini devops-cli-service:local -- sh -c '(sleep 0.2 &); sleep 1; ! grep -ls "^State:[[:space:]]*Z" /proc/[0-9]*/status'`

## 2. Alert

Kind: behavior.

- [x] 2.1 Add the promtool case of `DevopsPodProcessesNearLimit` to `tests/fixtures/prometheus_rules/roadmap_service_tests.yaml`.
  - Verification: `$ uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py`
- [x] 2.2 Add the rule `DevopsPodProcessesNearLimit` to the group `roadmap-service`.
  - Verification: `$ uv run devops ci test tests/prometheus/test_k8s_monitoring_alerting.py`

## 3. Documents

Kind: documents.

- [x] 3.1 Name the init of the Service and MCP server containers and the alert in `docs/CLUSTER.md`, and the alert in `k8s/README.md`.
  - Verification: `$ uv run devops ci docs`
