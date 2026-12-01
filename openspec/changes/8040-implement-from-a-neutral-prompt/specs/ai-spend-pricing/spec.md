## MODIFIED Requirements

### Requirement: Every model of the Service template is priced or local
Every chat and embedding model that `k8s/devops/configmap.example.yaml` names SHALL be a gateway group of `CONST_AI_GATEWAY_HOSTED_MODELS` or of `CONST_AI_GATEWAY_LOCAL_GROUPS`, or a model with a local prefix. A hosted group SHALL have a price, and a local group SHALL be local.

#### Scenario: The models of the Service template
- **WHEN** the models of `ai.model` and of each task in the template are read
- **THEN** no hosted group has the pricing source `unknown`, and each local group is local
