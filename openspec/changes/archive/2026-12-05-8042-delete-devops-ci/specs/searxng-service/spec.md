## MODIFIED Requirements

### Requirement: Only the roadmap Service and stage Jobs call the pod
NetworkPolicy `searxng-perimeter-ingress` SHALL admit TCP 8080 ingress only from the roadmap-service pods (`app.kubernetes.io/name: roadmap-service`), the stage Job pods (`app.kubernetes.io/component: roadmap-stage`), and namespace `monitoring`. No Ingress, Traefik route, or tunnel entry SHALL name the service. Only `searxng-clients` and `searxng-stage-clients` in namespace `devops` SHALL allow egress to port 8080.

#### Scenario: Another pod may call the service
- **WHEN** a person runs `uv run devops k8s searxng-check` and `kubectl get ingress --all-namespaces`
- **THEN** the connect of the throwaway pod that is no client of the service to port 8080 is `blocked`, no Ingress has the Service `searxng` as a backend, and `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` passes only when the roadmap-service pods (via `searxng-clients`) and the stage Job pods (via `searxng-stage-clients`) reach the service on port 8080 and the runner Job pod does not

#### Scenario: The monitoring namespace reaches the scrape port
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the branch that changes `k8s/devops/searxng/networkpolicy.yaml`
- **THEN** the check exits 0, the policy admits namespace `monitoring` on TCP 8080, and the runner Job pod still reaches no SearXNG port

### Requirement: The deploy stack and the kustomizations list every file
Every file of `k8s/devops/searxng/` SHALL be in its `kustomization.yaml`, in `k8s/devops/kustomization.yaml` as the folder, and in `PRODUCT_MANIFESTS_BY_STACK["devops"]`, or in `PRODUCT_POST_HELM_BY_STACK["devops"]` when it needs the `monitoring.coreos.com` CRDs; `k8s/devops/searxng/servicemonitor.yaml` SHALL be in the second.

#### Scenario: A file is in one list only
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` renders Application `devops`, and `uv run devops k8s deploy-stack --stack devops --dry-run` lists its manifests
- **THEN** the render and the list of the dry run each hold every file of `k8s/devops/searxng/`

### Requirement: The settings keep only keyless engines
The settings SHALL keep, with `use_default_settings` and `engines.keep_only`, the engines `duckduckgo`, `wikipedia`, `github`, `arxiv`, `mdn` and `docker hub`, and no other. They SHALL keep none of `brave`, `braveapi`, `google`, `bing`, `startpage`, `mojeek`, `qwant`, `stackoverflow`, `askubuntu` and `superuser`.

#### Scenario: A suspended engine is kept
- **WHEN** a person runs `uv run devops k8s searxng-check`
- **THEN** no reply holds a hit of an engine that must stay off, no `unresponsive_engines` list names one, and the command exits 0

#### Scenario: The settings render with the six kept engines
- **WHEN** a person runs `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` over `k8s/devops/searxng/configmap.yaml`
- **THEN** the render succeeds

#### Scenario: The general category holds a hit
- **WHEN** a person runs `uv run devops k8s searxng-check` on the cluster after the rollout of `k8s/devops/searxng/configmap.yaml`
- **THEN** the row of the general category holds at least one hit, and the command exits 0

### Requirement: The settings hold an OpenMetrics password placeholder
The `searxng-settings` ConfigMap SHALL set `general.open_metrics` to the placeholder `${SEARXNG_METRICS_PASSWORD}`, SHALL hold no password, and SHALL add no retry key.

#### Scenario: The k8s check accepts the placeholder settings
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs on the branch that changes `k8s/devops/searxng/configmap.yaml`
- **THEN** the check exits 0, reports no error for that ConfigMap, and the settings hold no password and no retry key

### Requirement: The pod renders its settings at start
The SearXNG Deployment SHALL render `/etc/searxng/settings.yml` at pod start from the `searxng-settings` ConfigMap and the `password` key of Secret `searxng-metrics-auth` into the `settings-rendered` `emptyDir`, and SHALL mount that rendered file in place of the ConfigMap file.

#### Scenario: The rendered settings hold the password of the Secret
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs `render-settings` with a password that holds `&`, `\` and `|`
- **THEN** the init container exits 0, the rendered `general.open_metrics` is that password, and it logs nothing

#### Scenario: The live check answers after the rollout
- **WHEN** `uv run devops k8s searxng-check` runs after the rollout of `k8s/devops/searxng/deployment.yaml`
- **THEN** the check exits 0 and its `general` row holds at least one hit

### Requirement: A ServiceMonitor scrapes the engine metrics
A ServiceMonitor SHALL scrape `/metrics` of Service `searxng` on its port `http` every 15 s, with basic auth from the `username` and `password` keys of Secret `searxng-metrics-auth`, and `PRODUCT_POST_HELM_BY_STACK` of the `devops` stack SHALL list it.

#### Scenario: The k8s check and the deploy dry run hold the new ServiceMonitor
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` and `uv run devops k8s deploy-stack --stack devops --dry-run` run on the branch that creates `k8s/devops/searxng/servicemonitor.yaml`
- **THEN** the check exits 0, reports no error for the monitor, and the dry run lists it after the Helm releases

### Requirement: The pod starts without the metrics Secret
The reference of the init container `render-settings` to Secret `searxng-metrics-auth` SHALL be optional. When the Secret or its key `password` is missing, `render-settings` SHALL write an empty `general.open_metrics`, which turns the OpenMetrics endpoint off, SHALL log one line that names Secret `devops/searxng-metrics-auth`, and SHALL exit 0.

#### Scenario: The pod starts without the metrics Secret
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` runs `render-settings` with no Secret `searxng-metrics-auth`
- **THEN** the init container starts and exits 0, the rendered settings hold an empty `general.open_metrics`, and its log is one line that names `devops/searxng-metrics-auth`
