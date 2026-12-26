---
applies_to:
  - "tool:helm"
sources:
  - "https://helm.sh/"
  - "https://github.com/helm/helm"
reviewed: "2026-10-28"
tags:
  - "helm"
  - "k8s"
  - "kubernetes"
---

# Knowledge Base: Helm (Kubernetes Package Manager)

## 1. Overview & Purpose

Helm is the standard package manager for Kubernetes, enabling developers and DevOps teams to define, install, upgrade, and version complex Kubernetes applications using reusable packages called Charts. In the `devops-cli` ecosystem, Helm powers automated stack deployment (`devops k8s deploy-stack`), managing Prometheus, Grafana, ArgoCD, Tempo, and OpenTelemetry collector charts.

On a cluster that Argo CD manages, such as the homelab, Argo CD renders these charts with `helm template` and owns their objects. Helm keeps no release there. `devops argo cd applications retire-helm-records` deletes the release records that an earlier `helm upgrade --install` left (`k8s/README.md`, Bootstrap & Adoption).

---

## 2. Usage Information & Architecture

- **Chart Repositories & Dependency Management**: Automatically adds and updates upstream Helm repositories (e.g. `prometheus-community`, `grafana`, `grafana-community`, `argo`).
- **Release Lifecycle Management**: Performs atomic, idempotent release upgrades (`helm upgrade --install`) with wait flags and rollback protection.
- **Values Customization**: Parameterizes deployments via custom YAML values files, configuring resource limits, persistence volumes, and ingress rules.
- **Stack Automation**: Integrated directly into `src/devops_cli/commands/k8s/` for one-command workstation stack deployments (`devops k8s deploy-stack --stack infra`).

---

## 3. Common & Advanced Commands

### DevOps CLI Stack Deployment
```bash
# Bootstrap, deploy and teardown read the environment tree: the checkout of the infra repo in
# infra.repos, or --k8s-dir <tree> (--dir <tree> for bootstrap).
# Deploy all workstation stacks (infra, llm, all)
devops k8s deploy-stack --stack all

# Deploy specific infra stack
devops k8s deploy-stack --stack infra

# Teardown stack cleanly
devops k8s teardown-stack --stack infra
```

### Standard & Advanced Helm Commands
```bash
# Add and update Helm repositories
helm repo add example https://charts.example.com
helm repo update

# Install or upgrade a release, with a rollback on failure
helm upgrade --install example-app example/example-app \
  --namespace example \
  --create-namespace \
  --values values.yaml \
  --rollback-on-failure \
  --timeout 5m0s

# List installed releases across all namespaces
helm list --all-namespaces

# Inspect active user-supplied values of a release
helm get values example-app -n example

# View complete rendered manifest of a release
helm get manifest example-app -n example

# Rollback a release to a previous revision
helm rollback example-app 1 -n example

# Uninstall a release
helm uninstall example-app -n example
```

---

## 4. Best Practice Guidance

1. **Always Use `--rollback-on-failure` and `--timeout`**: If an upgrade fails (e.g. pods fail readiness probes), Helm rolls back automatically to the previous working release. Helm 4 deprecated `--atomic`, the name of this flag in Helm 3.
2. **Deterministic Chart Versions**: Always lock chart versions (`--version <semver>`) in production scripts rather than pulling floating latest charts.
3. **Template Validation**: Run `helm template <release> <chart> -f values.yaml | kube-linter lint -` to lint generated manifests prior to applying them to live clusters.
4. **Separate Values from Code**: Maintain environment-specific values files (`values-local.yaml`, `values-prod.yaml`) outside core application logic.
5. **No Helm Command on a Release That Argo CD Renders**: Do not run `helm upgrade`, `helm rollback` or `helm uninstall` against a release that an Application of the environment tree (`argocd/apps/` of dan-petty/homelab) renders. A rollback or an uninstall acts on objects that Argo CD owns, and an uninstall can delete a chart's PersistentVolumeClaim and its data. Change the chart version or the values in git, and Argo CD syncs the change (`devops argo cd applications sync <application>`). To undo a change, revert its commit.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Provenance Verification**: Enable chart verification (`--verify`) with GPG keyrings when consuming third-party Helm charts.
- **Sensitive Values**: Never commit plaintext passwords or API keys in `values.yaml` files. A platform Secret comes from `devops k8s push-secrets` (OS keyring), and a service Secret comes from an `ExternalSecret` of the External Secrets Operator (ADR 0033). Do not inject a secret into a manifest at render time.
- **Namespace Isolation**: Always deploy charts into dedicated namespaces (`--namespace <name> --create-namespace`) with restricted Pod Security Standards.

---

## 6. General Standards & Reference Guidelines

- **Chart Standards**: Follow standard Helm chart conventions (`Chart.yaml` apiVersion v2, `templates/`, `values.yaml`).
- **Release Naming**: Use lowercase kebab-case naming for all Helm releases (e.g. `prometheus-stack`, `argocd-server`).

---

## 7. Official References & Published Artifacts

- **Project Homepage**: [helm.sh](https://helm.sh/)
- **Public Git Repository**: [github.com/helm/helm](https://github.com/helm/helm)
- **Artifact Hub (Charts)**: [artifacthub.io](https://artifacthub.io/)
- **DevOps CLI Stack Deployment**: [src/devops_cli/commands/k8s/](../../../../commands/k8s/)
