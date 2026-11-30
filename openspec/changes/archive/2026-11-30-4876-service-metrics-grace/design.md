# Design

## Decisions

- **Transport.** The Service keeps the Prometheus scrape path and serves `GLOBAL_METRICS.registry` with `prometheus_client.start_http_server` on a port of its own. The daemon thread of that server serves until the process exits, so the scrape reads the counts of the drain after uvicorn closed port 8000.
- **Port.** Port 8001 (`CONST_SERVICE_METRICS_PORT`). uvicorn owns port 8000 and closes it on SIGTERM. The server binds the `--host` of `devops serve`, so a workstation run on `127.0.0.1` does not open the port on other interfaces.
- **Start.** The lifespan of `create_service_app` starts the server before the rows start, through the `start_metrics` argument, which defaults to `start_metrics_server`. `metrics_port` defaults to None, so a test or a caller that does not ask for the server binds no second port (ADR 0007). The Service keeps no handle to stop the server.
- **Scrape wait.** After `drain_and_stop` returns, which includes the return of the Lease of the rows, the stop logs `MESSAGES.serve.scrape_wait` and sleeps `CONST_SERVICE_STOP_SCRAPE_WAIT_SECONDS` (60 s, one scrape interval) through the sleep of the Service. The next pod takes the Lease before the wait, so the wait does not delay the rows. With no metrics port, the stop does not wait, because no scrape can read the counts.
- **Grace period.** 720 s: the preStop sleep of 10 s, the drain wait of 600 s, the cut wait of 30 s, the Lease return of 5 s, the exit of 15 s and the scrape wait of 60 s. A test holds the relation: the constant is more than the drain, the cut and the scrape wait together.
- **NetworkPolicy.** `roadmap-service-ingress` admits TCP 8001 from namespace `monitoring` and drops the TCP 8000 rule, because no scrape uses port 8000 after the change. Traefik still reaches port 8000.

## Rejected alternatives

- **OTLP push through the exporter seam (#1319), with a flush at the end of the drain.** It needs the exporter seam and a flush step, and it replaces the scrape path that the alerts and dashboards read.
- **Keep only the uvicorn `/metrics` route.** uvicorn closes its socket before the drain, so each scrape of the drain fails.
- **Start the server in `devops serve` before `uvicorn.run`.** The command tests would start a real server, and the app tests would not cover the wiring.
- **A wait of 0 s or of 600 s.** With 0 s, the last increment can miss the last scrape. With 600 s, the rollout waits for no extra scrape.
- **A setting for the wait.** The stop phases are constants, and no evidence shows that the wait varies.
- **Keep both the 8000 and the 8001 rules of the NetworkPolicy.** No scrape uses port 8000 after the change.
