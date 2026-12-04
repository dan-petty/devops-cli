---
applies_to:
  - "python>=3.14"
sources:
  - "https://github.com/dan-petty/devops-cli/blob/main/docs/CLUSTER.md"
  - "https://github.com/argoproj/argo-helm"
  - "https://github.com/prometheus-community/helm-charts"
reviewed: "2026-11-25"
tags:
  - "tasks"
  - "kubernetes"
---

# Knowledge Base Task: Local Kubernetes Stack Deployment & Teardown

## 1. Overview & Purpose

Local Kubernetes stack automation in `devops-cli` allows developers to bootstrap, configure, deploy, and teardown complete cloud-native infrastructure stacks on local Minikube clusters with a single command. Supported stacks include Prometheus metrics collection, Grafana dashboards, ArgoCD GitOps reconciliation, Grafana Tempo distributed tracing, OpenTelemetry collectors, the local LLM stack and centralized logging.

devops-cli ships only the product base `k8s/devops`. The manifests and the chart values of the other stacks are in the environment tree, the `k8s/` folder of the infra repository (dan-petty/homelab). A command takes the tree from `--k8s-dir`, else from `infra.repos`.

---

## 2. Architecture & Stack Definitions

```mermaid
flowchart TD
    A[devops k8s bootstrap] --> B[Minikube Docker Driver Cluster]
    B --> N[kubectl apply -k of the environment tree: namespaces, cloudflared]
    N --> S[push-secrets: cluster Secrets from the OS keyring]
    S --> C[deploy-stack --stack infra]
    S --> D[deploy-stack --stack llm]
    S --> E[deploy-stack --stack logging]
    C --> F[Argo CD, monitoring, OTel, Tempo, Pyroscope]
    D --> G[Ollama, Open-WebUI, Qdrant, Valkey, LLM gateway]
    E --> H[Loki]
```

- **Stack Metadata**:
  - `infra`: Argo CD in `argocd`; the Argo Workflows controller in `argo-workflows`; Grafana Kubernetes Monitoring (`k8s-monitoring`), Prometheus, Grafana, dcgm-exporter and Pyroscope in `monitoring`; the OpenTelemetry Collector and Tempo in `otel`.
  - `llm`: Local LLM stack (Ollama, Open-WebUI, Qdrant Vector DB, Valkey Cache, LiteLLM gateway) in `llm` namespace.
  - `logging`: Loki in `logging` namespace.
  - `devops`: devops-cli's cluster Jobs and roadmap-service in `devops` namespace; deploy-stack renders their ConfigMap `devops-cli-config` from `config.yaml`, and on an Argo CD-managed cluster sets the homelab hosts on the Applications `devops` and `ingress`.
  - `gitea`: Gitea, the internal forge and container registry, in `gitea` namespace; its push needs the Gitea admin password in the keyring (`devops config set gitea.admin_password`), and `devops k8s doctor --stack gitea` checks the live stack after the deploy.
  - `all`: `infra`, `llm`, `logging`, `devops` and `gitea`.
- **Cluster Secrets**: right after the namespaces, `deploy-stack` pushes every Secret its stacks read from the OS keyring (`devops k8s push-secrets`, workstation keyring → cluster), so the keyring must be unlocked (`devops devcontainer unlock-keyring`). `devops k8s deploy-stack --no-push-secrets` skips the push on a cluster without a keyring.

---

## 3. Useful Usage Information & Common Commands

### Stack Deployment Commands
```bash
# 1. Inspect available contexts and switch to target cluster
devops k8s contexts
devops k8s switch-context docker-desktop  # Target Docker Desktop
# Or switch to Minikube (autostarts cluster if stopped)
devops k8s switch-context minikube

# 2. Bootstrap local Minikube cluster explicitly with GPU passthrough
devops k8s bootstrap --dir <homelab-checkout>/k8s

# 3. Deploy the infrastructure stack (Argo CD, monitoring, OpenTelemetry & Tempo)
devops k8s deploy-stack --stack infra --k8s-dir <homelab-checkout>/k8s

# 4. Deploy local LLM stack (Ollama, Open-WebUI, Qdrant, Valkey, gateway)
devops k8s deploy-stack --stack llm --k8s-dir <homelab-checkout>/k8s

# 5. Preview a deploy: releases, manifests, and the Secrets it pushes (key names only).
#    The devops stack needs service.repos and the GitHub App (service.github_app) in
#    config.yaml first.
devops k8s deploy-stack --stack all --k8s-dir <homelab-checkout>/k8s --dry-run

# 6. Write or check the cluster Secrets from the keyring alone
devops k8s push-secrets --k8s-dir <homelab-checkout>/k8s --dry-run    # no request: the requests a push would make, in order
devops k8s push-secrets --k8s-dir <homelab-checkout>/k8s --plan       # reads the keyring and the cluster: each key's state
devops k8s push-secrets --k8s-dir <homelab-checkout>/k8s --only llm/qdrant-api-key

# 7. Run one devops command as a Job in the cluster (after `devops k8s deploy-stack --stack devops`)
devops k8s run-job -- ai gateway status --format json

# 8. Check deployed pod health across all namespaces
devops k8s pods --all-namespaces

# 9. Teardown stack cleanly
devops k8s teardown-stack --stack llm --k8s-dir <homelab-checkout>/k8s
```

---

## 4. Best Practice Guidance

1. **Sequential Bootstrap**: Ensure `devops k8s bootstrap` completes and all nodes report `Ready` before launching stack deployments.
2. **Resource Allocation**: Ensure Minikube has sufficient CPU/memory (`--cpus=4 --memory=8192` or GPU node) when running multiple concurrent stacks.
3. **Idempotent Deployments**: `deploy-stack` uses `helm upgrade --install --wait --timeout <t>` (plus `--force-conflicts` on Helm 4) and recovers stuck releases, so it can be re-run safely.
4. **Clean Teardown**: Run `teardown-stack` before deleting clusters to allow Helm hooks and finalizers to release external resources cleanly.
5. **Multi-Namespace Root Kustomization**: The root `kustomization.yaml` of the environment tree coordinates child namespaces without setting a single top-level `namespace:` override.
6. **Cluster Target Verification**: Run `devops k8s contexts` or `devops k8s status` before executing `deploy-stack` to ensure workloads are deployed to the intended cluster context (e.g. Minikube vs. Docker Desktop vs. Cloud EKS).

---

## 5. Security Recommendations & Zero-Trust Policies

- **Namespace Segregation**: Keep controllers isolated in dedicated namespaces (`monitoring`, `argocd`, `otel`, `llm`).
- **Workstation vs. Production Dual-Mode Guidance**:
  - Local workstation manifests use NodePort, hostPort, and `IfNotPresent` pull policies for offline testing.
  - Production deployments must transition to `ClusterIP`, ingress controllers with TLS certificates, non-root users, read-only root filesystems, and strict NetworkPolicies.
- **Cluster Secrets from the Keyring**: Never create Secrets with `kubectl create secret --from-literal`, which puts the value in the process list and shell history. `devops k8s push-secrets` server-side applies them from stdin, and `devops config set cloudflare.tunnel_token` stores a typed value at a hidden prompt.
- **Initial Credentials**: Extract and securely store the ArgoCD initial admin secret, then rotate it immediately:
  ```bash
  kubectl get secret -n argocd argocd-initial-admin-secret -o jsonpath='{.data.password}' | base64 -d
  ```

---

## 6. General Standards & Reference Guidelines

- **Port Forward Target Mapping**:
  - ArgoCD UI: `http://localhost:8080` (namespace: `argocd`)
  - Grafana Dashboards: `http://localhost:8030` (namespace: `monitoring`)
  - Prometheus Query: `http://localhost:8090` (namespace: `monitoring`)
  - Tempo HTTP API: `http://localhost:3200` (namespace: `otel`)
  - OTLP Traces: `localhost:4317` (gRPC) / `localhost:4318` (HTTP)
  - Ollama Inference: `http://localhost:11434` (namespace: `llm`)
  - Open-WebUI: `http://localhost:3000` (namespace: `llm`)
  - Qdrant Vector DB: `http://localhost:6333` (HTTP) / `:6334` (gRPC)
  - Valkey Cache: `localhost:6379` (namespace: `llm`)

---

## 7. Official References & Published Artifacts

- **Prometheus Community Charts**: [github.com/prometheus-community/helm-charts](https://github.com/prometheus-community/helm-charts)
- **Grafana Community Charts**: [github.com/grafana-community/helm-charts](https://github.com/grafana-community/helm-charts)
- **ArgoCD Official Charts**: [github.com/argoproj/argo-helm](https://github.com/argoproj/argo-helm)
- **Qdrant Helm Charts**: [github.com/qdrant/qdrant-helm](https://github.com/qdrant/qdrant-helm)
- **Open-WebUI Helm Charts**: [github.com/open-webui/helm-charts](https://github.com/open-webui/helm-charts)
- **DevOps CLI Kubernetes Module**: [src/devops_cli/commands/k8s/](../../../../commands/k8s/)
