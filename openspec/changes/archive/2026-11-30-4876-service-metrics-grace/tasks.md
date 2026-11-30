# Tasks

## 1. Behavior: the metrics server and the scrape wait

- [x] 1.1 Add failing tests: the lifespan starts the metrics server on its host and port with the registry of `GLOBAL_METRICS`, the default app starts none and does not wait, the stop waits `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` after the drain with the server up, the grace period covers the waits, the real start serves a loopback port, and `devops serve --service` passes the metrics port and lists its bind in the dry run (`tests/server/test_service_metrics_server.py`, `tests/server/test_server.py`).
  - Verification: `$ uv run devops ci test tests/server/test_service_metrics_server.py tests/server/test_server.py`
- [x] 1.2 Add `CONST_SERVICE_METRICS_PORT` and `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS`, set `CONST_SERVICE_STOP_GRACE_SECONDS` to 720, add `start_metrics_server` and the `metrics_host`, `metrics_port` and `start_metrics` arguments of `create_service_app`, the scrape wait and its log line, and pass the port from `devops serve --service`.
  - Verification: `$ uv run devops ci test tests/server/test_service_metrics_server.py tests/server/test_server.py tests/server/test_server_service.py`

## 2. Manifests

- [x] 2.1 Set `prometheus.io/port: "8001"`, the container port `metrics` (8001) and `terminationGracePeriodSeconds: 720` in `k8s/devops/roadmap-service/deployment.yaml`, and admit TCP 8001 in place of TCP 8000 from `monitoring` in `k8s/devops/roadmap-service/networkpolicy.yaml`.
  - Verification: `$ uv run devops ci --check --only k8s`

## 3. Documents

- [x] 3.1 Describe the metrics server, the scrape wait and the grace period of 720 s in `docs/CLUSTER.md`.
  - Verification: `$ uv run devops ci --check --only docs`
