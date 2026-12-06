## MODIFIED Requirements

### Requirement: A model call in the cluster is sent at most two times
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set `ai.max_retries` to 1, and the ConfigMap that a deploy renders from it SHALL keep that value.

#### Scenario: A deploy renders the ConfigMap from the repository's template
- **WHEN** the active config sets `service.repos` and the App's settings, and the ConfigMap is rendered from `k8s/devops/configmap.yaml`
- **THEN** the rendered config validates as settings with `ai.max_retries` 1

### Requirement: The ConfigMap template names the reference models
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set `ai.reference_model` to `qwen3.8:27b` and `ai.reference_embedding_model` to `qwen/qwen3-embedding-8b`, so the spend reports of the Service value local tokens at the hosted prices of these two models. The comment above the keys SHALL give the owner decision, its date 2026-11-09, the three prices, and the file `pricing_overrides.json` whose price wins over the price in the template.

#### Scenario: The rendered template is read
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` renders `k8s/devops/configmap.yaml` and validates it as settings
- **THEN** `ai.reference_model` is `qwen3.8:27b` and `ai.reference_embedding_model` is `qwen/qwen3-embedding-8b`

#### Scenario: The comment is read
- **WHEN** `uv run pre-commit run check-yaml --all-files --hook-stage manual` validates `k8s/devops/configmap.yaml`
- **THEN** the YAML template validates cleanly with its reference model pricing defaults

### Requirement: The ConfigMap template holds the doubled stage limits
The ConfigMap template `k8s/devops/configmap.yaml` SHALL set each attempt limit of `roadmap.stage` to two times its code default.

#### Scenario: The stage limits are read
- **WHEN** the template is validated as settings
- **THEN** `plan_defect_limit` of `roadmap.stage` is two times its `DEFAULT_` constant

### Requirement: The ConfigMap render refuses a key that no setting declares
The render of ConfigMap `devops-cli-config` from `k8s/devops/configmap.yaml` SHALL refuse a template whose config holds a key that no settings model declares, and SHALL name each such key by its dotted path. The settings models ignore an unknown key, so without the refusal a key that a change removed from the settings stays in the template with no error.

#### Scenario: A template holds an unknown key
- **WHEN** the render reads a template whose config holds `telemetry.not_a_setting` and the section `not_a_section`
- **THEN** it raises `KubernetesContextError`, and the message names `not_a_section` and `telemetry.not_a_setting`

#### Scenario: The committed template renders
- **WHEN** `uv run devops k8s deploy-stack --stack devops --dry-run` renders the ConfigMap from `k8s/devops/configmap.yaml`
- **THEN** the render names no unknown key
