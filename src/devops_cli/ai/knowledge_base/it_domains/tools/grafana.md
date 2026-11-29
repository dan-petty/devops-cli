---
applies_to:
  - "tool:grafana@11.5.*"
sources:
  - "https://grafana.com/docs/"
  - "https://github.com/grafana/grafana"
reviewed: "2026-10-15"
tags:
  - "grafana"
  - "observability"
  - "telemetry"
---

# Knowledge Base: Grafana (Observability & Telemetry Visualization)

## 1. Overview & Purpose

Grafana is the open-source analytics and interactive visualization web application. In the `devops-cli` ecosystem, Grafana visualizes workstation metrics collected by Prometheus, distributed traces from Tempo / OpenTelemetry, container health metrics, and CLI subcommand execution performance.

---

## 2. Usage Information & Architecture

- **Automated Provisioning**: Configured with automated datasource provisioning for Prometheus (`http://prometheus-server.monitoring.svc:80`) and Tempo (`http://tempo.otel.svc.cluster.local:3200`).
- **Pre-baked Workstation Dashboards**: Provides dashboards for workstation CPU/memory metrics, Kubernetes cluster utilization, and DevOps CLI command execution latency.
- **CLI Subcommand**: `devops grafana` provides dashboard listing, datasource testing, and dashboard export.

---

## 3. Common & Advanced Commands

### DevOps CLI Grafana Commands
```bash
# List available dashboards and provisioned panels
devops grafana dashboards list

# List configured Grafana datasources
devops grafana datasources list
```

### Standard Grafana API & Port-Forwarding Commands
```bash
# Port-forward Grafana to local workstation port 3000
kubectl port-forward svc/grafana -n monitoring 3000:80

# Query Grafana API for active datasources
curl -s -u admin:admin http://localhost:3000/api/datasources | jq .

# Export a dashboard JSON definition
curl -s -u admin:admin http://localhost:3000/api/dashboards/uid/devops-cli-overview | jq . > dashboard.json
```

### Sample Dashboard Provisioning Manifest
```yaml
apiVersion: 1
providers:
  - name: "DevOps CLI Dashboards"
    orgId: 1
    folder: "DevOps"
    type: file
    disableDeletion: false
    updateIntervalSeconds: 10
    options:
      path: /var/lib/grafana/dashboards
```

---

## 4. Best Practice Guidance

1. **Declarative Dashboard Provisioning**: Manage dashboards as JSON files in Git (`dashboards/`) and provision them declaratively rather than creating them ad-hoc in the UI.
2. **Standard Variable Filters**: Include template variables (`$namespace`, `$pod`, `$interval`) in all dashboards to enable fast scoping and exploration.
3. **Alert Rule Consistency**: Configure alerting rules alongside panel definitions using unified Alertmanager endpoints.
4. **Time Range Scoping**: Set the default time range and the refresh to the sample interval of the series. A dashboard of series that get a sample each 15 min, such as the OTLP series of devops-cli, opens on `now-24h` and refreshes each minute (`devops-cli.json`, #4707). A dashboard of series that Prometheus scrapes each 15 s to 60 s can open on `now-1h`.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Default Credential Rotation**: Change default `admin:admin` credentials upon initial stack deployment.
- **Anonymous Access**: Disable anonymous access (`auth.anonymous.enabled = false`) in production or shared environments.
- **TLS Termination**: Enforce TLS encryption on all external ingress endpoints.

---

## 6. General Standards & Reference Guidelines

- **Port Conventions**: Internal container port `3000`, service port `80`.
- **Datasource Naming**: Standardized datasource identifiers: `Prometheus` (default metrics) and `Tempo` (default traces).

---

## 7. Official References & Published Artifacts

- **Project Homepage**: [grafana.com](https://grafana.com/)
- **Public Git Repository**: [github.com/grafana/grafana](https://github.com/grafana/grafana)
- **Published Container Image**: [hub.docker.com/r/grafana/grafana](https://hub.docker.com/r/grafana/grafana)
- **DevOps CLI Grafana Integration**: [src/devops_cli/commands/grafana.py](../../../../commands/grafana.py)
- **DevOps CLI Grafana Client**: [src/devops_cli/grafana/client.py](../../../../grafana/client.py)
