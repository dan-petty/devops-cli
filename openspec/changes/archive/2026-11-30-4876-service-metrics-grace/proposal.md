# Proposal: #4876

## Why

#4876: a count that the roadmap Service makes while it stops is lost. On SIGTERM, uvicorn closes its listening socket and then drains the rounds in flight for up to 600 s. In that time `/metrics` on port 8000 answers no scrape, so each counter increment of the drain never gets to Prometheus. On 2026-11-10 the jobs counter of a pod showed 7 reports for the 8 reports in Loki.

## What Changes

- `create_service_app` gets `metrics_host`, `metrics_port` and `start_metrics`. With a metrics port, the start serves `GLOBAL_METRICS.registry` from a prometheus-client server on that port, which runs until the process exits. After the drain, the stop logs a line and waits `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` (60 s), one scrape interval.
- `start_metrics_server` in `src/devops_cli/server/service.py` is the real start: `prometheus_client.start_http_server`. A test gives the app an in-memory start through `start_metrics`.
- `devops serve --service` passes its `--host` and `CONST_SERVICE_METRICS_PORT` (8001). Its dry run lists the bind of the metrics port.
- `CONST_SERVICE_STOP_GRACE_SECONDS` and `terminationGracePeriodSeconds` of `deployment/roadmap-service` go from 660 to 720.
- The Deployment sets `prometheus.io/port: "8001"` and the container port `metrics` (8001). The NetworkPolicy `roadmap-service-ingress` admits TCP 8001 from namespace `monitoring` in place of TCP 8000.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-service-counters`: the Service serves its counters on a port of its own until the process exits, and waits one scrape interval after the drain.
- `roadmap-service-limits`: the grace period covers the scrape wait, and the requirement no longer says that the pod has no preStop hook, because #6058 added a preStop sleep.

## Impact

- `src/devops_cli/server/service.py`, `src/devops_cli/commands/serve.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`
- `k8s/devops/roadmap-service/deployment.yaml`, `k8s/devops/roadmap-service/networkpolicy.yaml`
- `docs/CLUSTER.md`
- `tests/server/test_service_metrics_server.py`, `tests/server/test_server.py`
- A stop of an idle pod takes about 70 s in place of about 10 s, and a stop with a round in flight takes at most 12 minutes.
- The live scrape on port 8001 needs the monitoring egress rule of dan-petty/homelab#282, which merged on 2026-11-27.

## Feasibility

- The source of uvicorn 0.55.0 confirms the premise: `Server.shutdown` logs "Shutting down", closes each server and socket, and only then sends the lifespan shutdown event, where the Service drains its rounds. The `/metrics` route of `create_service_app` is served only by that uvicorn server.
- prometheus-client 0.26.0 `start_http_server(port, addr, registry)` starts a `WSGIServer` in a daemon thread and gives back the server and the thread. The thread stops only when the process exits.
- The contract test `tests/server/test_service_metrics_server.py` starts the real server on a loopback port and reads a counter of `GLOBAL_METRICS` from its `/metrics`.

## Existing Tool Considered

prometheus-client (`https://pypi.org/project/prometheus-client`, Apache-2.0 AND BSD-2-Clause, maintained) is already a dependency. Its `start_http_server` serves a registry on a port of its own from a daemon thread, which is the need. The change builds only the wiring: the start in the lifespan, the scrape wait, the manifest ports and the grace period. The change deletes no internal code: the `/metrics` route on port 8000 stays for a workstation run.
