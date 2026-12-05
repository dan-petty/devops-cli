## MODIFIED Requirements

### Requirement: No query reads the dropped labels
Every query of `k8s/devops/dashboards/ai-spend.json` that reads a `litellm_` series MUST NOT group by or filter on `client_ip` or `user_agent`.

#### Scenario: The dashboards and the alerts ignore the labels
- **WHEN** `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files` reads the target expressions of `ai-spend.json`
- **THEN** no `litellm_` expression names `client_ip` or `user_agent`

### Requirement: Gateway README names the run id header
`k8s/README.md` SHALL name `x-litellm-trace-id` and its `<job>-<item>-<attempt>-<8 hex>` run id form in a gateway section.

#### Scenario: Docs check passes with gateway README section
- **WHEN** `uv run pre-commit run docs-check --hook-stage manual --all-files` validates `k8s/README.md`
- **THEN** the docs check passes with the gateway section present
