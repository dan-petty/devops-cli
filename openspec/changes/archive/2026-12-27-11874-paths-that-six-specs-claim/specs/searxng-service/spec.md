## REMOVED Requirements

### Requirement: The Deployment pins the image by release and digest
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The base `searxng` of dan-petty/infra pins the image, and its spec `k8s-research-bases` has the requirement.

### Requirement: The pod meets Pod Security restricted
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The base `searxng` of dan-petty/infra sets the pod controls. Namespace `research` of dan-petty/homelab enforces Pod Security `restricted` (spec `research-stack`).

### Requirement: The server secret comes from a Secret and the settings hold none
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The base `searxng` of dan-petty/infra reads the Secret, and `k8s/cluster-secrets.toml` of dan-petty/homelab declares it.

### Requirement: The settings turn off the limiter and serve JSON
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: `k8s/research/settings.yml` of dan-petty/homelab holds the settings. The spec `k8s-searxng-check` tests the reply (Format json).

### Requirement: Only the roadmap Service calls the pod
**Reason**: The service left this repository (#7816). Only the egress of its clients in namespace `devops` is still a rule of this repository.
**Migration**: The spec `k8s-network-policies` keeps the egress of the clients (Egress to SearXNG on TCP 8080). The base `searxng` of dan-petty/infra holds the ingress rule for the label `searxng-client`, and the component `searxng-monitoring` of dan-petty/infra the one for namespace `monitoring`. The spec `research-stack` of dan-petty/homelab has the ingress from `devops` and `llm`. No spec keeps the sentence that no Ingress, route or tunnel names the service: `docs/CLUSTER.md` says it.

### Requirement: The pod reaches DNS and public HTTPS only
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The base `searxng` of dan-petty/infra holds the policy. The spec `k8s-searxng-check` tests it on the cluster (NetworkPolicy peers).

### Requirement: Granian replaces a worker before the memory limit
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The base `searxng` of dan-petty/infra sets `GRANIAN_WORKERS_MAX_RSS`. `k8s/research/kustomization.yaml` of dan-petty/homelab sets the memory, now a request and a limit of 743 Mi.

### Requirement: The settings keep only keyless engines
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: `k8s/research/settings.yml` of dan-petty/homelab holds the list (spec `research-stack`). The spec `k8s-searxng-check` tests that the other engines stay off, and `docs/CLUSTER.md` gives the reasons.

### Requirement: A SearXNG bump updates like any other image
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: Renovate updates the image in the base `searxng` of dan-petty/infra. No rule adds the note that names `devops k8s searxng-check`: `docs/CLUSTER.md` says when an agent runs the check.

### Requirement: The settings hold an OpenMetrics password placeholder
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The base `searxng` of dan-petty/infra and `k8s/research/settings.yml` of dan-petty/homelab hold the placeholder.

### Requirement: The pod renders its settings at start
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The init container `render-settings` of the base `searxng` of dan-petty/infra does it.

### Requirement: A ServiceMonitor scrapes the engine metrics
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The component `searxng-monitoring` of dan-petty/infra holds the ServiceMonitor (spec `k8s-research-bases`).

### Requirement: The pod starts without the metrics Secret
**Reason**: The service left this repository (#7816), so no change here can break this requirement.
**Migration**: The init container `render-settings` of the base `searxng` of dan-petty/infra does it.
