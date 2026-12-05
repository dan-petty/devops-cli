## MODIFIED Requirements

### Requirement: Traefik limits the deliveries of the product webhook route
The Traefik Middleware `devops/roadmap-service-rate-limit` SHALL let 60 requests a minute through, with a burst of 60, in one bucket for each value of `Cf-Connecting-Ip`. Each Ingress `devops/roadmap-service` that Argo CD or deploy-stack applies SHALL name it as `devops-roadmap-service-rate-limit@kubernetescrd`. Only `k8s/devops/roadmap-service/ingress.yaml` SHALL hold the Ingress.

#### Scenario: Argo CD renders the devops Application
- **WHEN** `kubectl kustomize k8s/devops` renders the objects of Application `devops`
- **THEN** the render holds the Middleware `devops/roadmap-service-rate-limit` with `average: 60`, `period: 1m`, `burst: 60` and `sourceCriterion.requestHeaderName: Cf-Connecting-Ip`
- **AND** the Ingress `devops/roadmap-service` of the render names `devops-roadmap-service-rate-limit@kubernetescrd`

#### Scenario: deploy-stack applies the Ingress
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` validates `k8s/devops/roadmap-service/ingress.yaml` and `uv run devops k8s deploy-stack --stack devops --dry-run` runs
- **THEN** Ingress `devops/roadmap-service` names `devops-roadmap-service-rate-limit@kubernetescrd` and `deploy-stack` orders `middleware.yaml` before `ingress.yaml`
