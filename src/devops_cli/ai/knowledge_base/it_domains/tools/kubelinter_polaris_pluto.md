---
applies_to:
  - "tool:kube-linter"
sources:
  - "https://github.com/stackrox/kube-linter"
  - "https://github.com/FairwindsOps/polaris"
  - "https://github.com/FairwindsOps/pluto"
reviewed: "2026-11-30"
tags:
  - "kube-linter"
  - "kubelinter"
  - "polaris"
  - "pluto"
  - "k8s"
---

# Knowledge Base: KubeLinter, Polaris & Pluto (Kubernetes Quality & Safety Suite)

## 1. Overview & Purpose

Kubernetes cluster safety and manifest quality require multi-layered static and runtime validation. The `devops-cli` ecosystem integrates three specialized tools:
1. **KubeLinter**: Static analysis tool for Kubernetes YAML files and Helm charts, checking for security best practices and misconfigurations.
2. **Polaris**: Best-practice audit of the resources of a live cluster or of manifests: security, reliability and efficiency checks of workloads, network policy coverage and risky RBAC bindings.
3. **Pluto**: Static utility that detects deprecated and removed Kubernetes API versions in manifests, Helm releases, and live clusters.

---

## 2. Usage Information & Architecture

- **Manifest Security Auditing (`KubeLinter`)**: Integrated in `src/devops_cli/security/kubelinter.py` to evaluate manifests against security rules (e.g. running as non-root, read-only root filesystems, resource limits).
- **Cluster Audit (`Polaris`)**: Integrated in `src/devops_cli/security/polaris.py`. It reads the cluster only through the `kube-api` profile of the tool sandbox. A `danger` check is a HIGH finding and a `warning` check is a MEDIUM finding. Polaris audits configuration: it does not report pods in a failed phase, services with no endpoint, or usage above a request.
- **API Deprecation Detection (`Pluto`)**: Integrated in `src/devops_cli/security/pluto.py` to identify deprecated `apiVersion` entries before cluster upgrades.

---

## 3. Common & Advanced Commands

### DevOps CLI Kubernetes Security Commands
```bash
# Lint the build of each Argo CD Application of the environment tree with KubeLinter and the
# .kube-linter.yaml of the repository. The tree comes from --k8s-dir, else from infra.repos
devops k8s lint --k8s-dir <homelab-checkout>/k8s

# Audit the resources of the live cluster with Polaris. A .polaris.yaml at the root of the
# repository that holds the environment tree changes the default checks
devops k8s audit

# Detect deprecated Kubernetes API versions with Pluto
devops k8s check-deprecated k8s/devops
```

### Standard Tool CLI Commands
```bash
# KubeLinter: Lint a directory of YAML manifests
kube-linter lint k8s/base/

# KubeLinter: Lint Helm chart templates
helm template my-chart | kube-linter lint -

# Polaris: Audit the live cluster and print only the failed checks
polaris audit --only-show-failed-tests --format pretty

# Polaris: Audit manifest files and write a JSON report
polaris audit --audit-path k8s/ --format json --output-file polaris-report.json

# Pluto: Scan local directory for deprecated APIs against target Kubernetes version
pluto detect-files -d k8s/ --target-versions k8s=v1.31.0

# Pluto: Scan the live Helm releases of all namespaces
# (`-n <namespace>` limits the scan to one namespace)
pluto detect-helm
```

---

## 4. Best Practice Guidance

1. **Enforce Resource Requests & Limits**: KubeLinter and Polaris flag pods without CPU/memory requests and limits; always specify `resources.requests` and `resources.limits`.
2. **Set Security Contexts**: Define `securityContext.runAsNonRoot: true` and `securityContext.readOnlyRootFilesystem: true` across all Deployment pod templates.
3. **Check Pluto Before Upgrades**: Run Pluto prior to upgrading Kubernetes cluster versions (e.g. v1.30 to v1.31) to catch removed API versions before they break deployments.
4. **Record Exemptions**: Put an exemption of a Polaris check in a Polaris config file or in a controller annotation, with its reason.

---

## 5. Security Recommendations & Zero-Trust Policies

- **Privilege Escalation**: Block `allowPrivilegeEscalation: true` and drop dangerous Linux capabilities (`capabilities.drop: ["ALL"]`).
- **Service Account Token Auto-Mounting**: Set `automountServiceAccountToken: false` on pods that do not interact with the Kubernetes API server directly.

---

## 6. General Standards & Reference Guidelines

- **Target Versions**: Keep Pluto target Kubernetes versions aligned with current production cluster runtimes.
- **Rule Configurations**: Customize KubeLinter rules in `.kube-linter.yaml` when specific architectural exceptions are required.

---

## 7. Official References & Published Artifacts

- **KubeLinter Homepage**: [kubelinter.io](https://www.stackrox.io/blog/kube-linter/) | [github.com/stackrox/kube-linter](https://github.com/stackrox/kube-linter)
- **Polaris Homepage**: [polaris.docs.fairwinds.com](https://polaris.docs.fairwinds.com/) | [github.com/FairwindsOps/polaris](https://github.com/FairwindsOps/polaris)
- **Pluto Homepage**: [pluto.docs.fairwinds.com](https://pluto.docs.fairwinds.com/) | [github.com/FairwindsOps/pluto](https://github.com/FairwindsOps/pluto)
- **DevOps CLI Kubernetes Audit Engines**:
  - [src/devops_cli/security/kubelinter.py](../../../../security/kubelinter.py)
  - [src/devops_cli/security/polaris.py](../../../../security/polaris.py)
  - [src/devops_cli/security/pluto.py](../../../../security/pluto.py)
