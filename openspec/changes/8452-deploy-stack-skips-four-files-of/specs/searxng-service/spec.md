## MODIFIED Requirements

### Requirement: A ServiceMonitor scrapes the engine metrics
A ServiceMonitor SHALL scrape `/metrics` of Service `searxng` on its port `http` every 15 s, with basic auth from the `username` and `password` keys of Secret `searxng-metrics-auth`.

#### Scenario: The k8s check and the deploy dry run hold the new ServiceMonitor
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` run on the branch that creates `k8s/devops/searxng/servicemonitor.yaml`
- **THEN** the check exits 0 and reports no error for the monitor

## REMOVED Requirements

### Requirement: The deploy stack and the kustomizations list every file
**Reason**: The requirement names `PRODUCT_MANIFESTS_BY_STACK` and `PRODUCT_POST_HELM_BY_STACK`, and the change #8452 removes both lists. `deploy-stack` builds `k8s/devops/kustomization.yaml`, so a file of the base needs no entry in the module. The requirement "The product base is built with Kustomize" of `k8s-environment-root` covers the rule.
**Migration**: None. Each file that a kustomization names is in the build that `deploy-stack` applies.
