## ADDED Requirements

### Requirement: Webhook Ingress enforces per-client concurrency and body size limits at Traefik

`k8s/devops/roadmap-service/middleware.yaml` MUST declare Traefik `inFlightReq` (`roadmap-service-in-flight`, keyed on `Cf-Connecting-Ip`) and `buffering` (`roadmap-service-body-limit`, capping request bodies at `26214400` bytes) middlewares, and `k8s/devops/roadmap-service/ingress.yaml` MUST attach both alongside `roadmap-service-rate-limit`.

#### Scenario: Rendered product base validates the hardened webhook middlewares and Ingress
- **WHEN** `kubectl kustomize k8s/devops | kubeconform -strict -summary -schema-location default -schema-location "https://raw.githubusercontent.com/datreeio/CRDs-catalog/b50f3fbc45169a14b6d2d3f767b32fd96ef4a3fa/{{.Group}}/{{.ResourceKind}}_{{.ResourceAPIVersion}}.json" -` and `uv run devops k8s lint k8s/devops` run
- **THEN** both commands exit 0 with zero schema or lint errors on `k8s/devops/roadmap-service/middleware.yaml` and `k8s/devops/roadmap-service/ingress.yaml`.
