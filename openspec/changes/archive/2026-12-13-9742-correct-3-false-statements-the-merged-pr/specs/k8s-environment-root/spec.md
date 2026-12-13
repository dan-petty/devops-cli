## MODIFIED Requirements

### Requirement: The kustomization orders the base for the two order rules
`k8s/devops/kustomization.yaml` SHALL set `sortOptions.legacySortOptions.orderFirst` to the default Kustomize kinds with `NetworkPolicy` and `Middleware` added after `PriorityClass`, and `orderLast` to `MutatingWebhookConfiguration` and `ValidatingWebhookConfiguration`. Argo CD SHALL build the same order, because it builds the same file.

#### Scenario: The order of the build of the base
- **WHEN** `uv run devops kustomize build k8s/devops` runs
- **THEN** it exits 0, the list `orderFirst` holds the 16 default kinds and the 2 added kinds (a custom `orderFirst` replaces the Kustomize defaults), each PriorityClass and each NetworkPolicy comes before each Deployment and each CronJob, and `Middleware` `roadmap-service-rate-limit` comes before `Ingress` `roadmap-service`
- **AND** each ServiceAccount, each ConfigMap, each PersistentVolumeClaim and each Service comes before each Deployment
