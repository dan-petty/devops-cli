---
applies_to:
  - "python>=3.14"
sources:
  - "https://opentelemetry.io/"
  - "https://prometheus.io/docs/concepts/metric_types/"
  - "https://github.com/dan-petty/devops-cli/blob/main/docs/TELEMETRY.md"
reviewed: "2026-11-25"
tags:
  - "tasks"
  - "telemetry"
---

# Knowledge Base Task: Workstation Telemetry & Observability

## 1. Overview & Purpose

Workstation Telemetry & Observability in `devops-cli` provides comprehensive visibility into CLI command execution, tool latencies, subprocess invocation durations, REST API request rates, and error distributions using OpenTelemetry trace spans and Prometheus metrics.

---

## 2. Architecture & Observability Flow

```mermaid
flowchart LR
    A[CLI Invocations / devops serve] --> B[trace_span Instrumentation]
    B --> C[Prometheus Metrics Scrape /metrics]
    B --> D[OTLP Exporter HTTP]
    C --> E[Prometheus Server :9090]
    D --> F[Tempo Tracing :3200]
    E --> G[Grafana Dashboards :3000]
    F --> G
```

- **In-Memory Metric Counters**: Automatically records total invocations, error counts, and latency histograms.
- **Trace Context Propagation**: Emits W3C `traceparent` headers to correlate CLI execution traces with background server operations.
- **Health Probes**: Evaluates connection reachability to OTLP collector endpoints (`devops telemetry test`).

---

## 3. Useful Usage Information & Common Commands

### Telemetry Commands
```bash
# Test connection to active OTLP telemetry collector and emit test span
devops telemetry test

# View telemetry status and endpoint configuration
devops telemetry status

# Scrape local Prometheus metrics directly
curl -s http://localhost:8000/metrics
```

---

## 4. Best Practice Guidance

1. **Non-Blocking Telemetry**: Telemetry emission must run asynchronously or with bounded short timeouts so that collector unreachability never slows down CLI commands.
2. **Standardized Attributes**: Use consistent attributes: `cli.command`, `process.executable.name`, `status`, `error.type`. Put each value under one name, the semantic convention name. A value that is the same for each span of the process, such as `process.pid`, `vcs.ref.name` or `k8s.cluster.name`, goes on the Resource only.
3. **Trace Root Cause Analysis**: Use Grafana Explore (Tempo datasource) or `devops telemetry profile` to trace slow subprocesses or investigate multi-step deployment failures.
4. **Scrape Frequency**: Configure Prometheus with a 10s–15s scrape interval for responsive workstation metrics.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Redact Sensitive Attributes**: Never attach authorization headers, tokens, SSH keys, or raw SQL queries to trace span attributes.
- **Local Collector Binding**: Ensure local collector and Tempo ports are bound to loopback or protected Kubernetes namespaces.

---

## 6. General Standards & Reference Guidelines

- **OTLP HTTP Endpoint**: Default `http://localhost:4318`; the exporter posts to its `/v1/traces`, `/v1/metrics` and `/v1/logs` paths.
- **OTLP gRPC**: devops-cli sends no OTLP over gRPC. A gRPC protocol or an endpoint on port `4317` turns export off with a warning that names the setting.

---

## 7. Official References & Published Artifacts

- **OpenTelemetry Standard**: [opentelemetry.io](https://opentelemetry.io/)
- **Prometheus Metrics Specification**: [prometheus.io/docs/concepts/metric_types/](https://prometheus.io/docs/concepts/metric_types/)
- **DevOps CLI Telemetry Tracer**: [src/devops_cli/telemetry/tracer.py](../../../../telemetry/tracer.py)
- **Telemetry Command Module**: [src/devops_cli/commands/telemetry.py](../../../../commands/telemetry.py)
