# deepseek-reasoning-budget Specification

## Purpose

Ensure every DeepSeek task in the committed Kubernetes ConfigMaps sets a reasoning effort budget so reasoning cannot consume the entire output token limit.

## Requirements

### Requirement: DeepSeek tasks set a reasoning effort budget
Every task in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` whose `model` names a DeepSeek model SHALL set a non-empty `reasoning_effort`.

#### Scenario: Committed ConfigMaps set reasoning_effort on DeepSeek tasks
- **WHEN** `tests/k8s/test_k8s_configmap.py` loads `configmap.yaml` and `configmap-sandbox.yaml`
- **THEN** all seven DeepSeek tasks (`stage`, `refine`, `refine_review`, `consolidate`, `implement`, `fix_checks`, `chat`) specify `reasoning_effort: medium`

### Requirement: The refine, consolidate and review tasks cap a reply
The tasks `refine`, `refine_review`, `consolidate`, `review` and `review_defects` in `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` SHALL set `max_tokens` to 64000. A reply of a reasoning model can have no end, so the cap SHALL stop it.

#### Scenario: The committed ConfigMaps cap the tasks
- **WHEN** `tests/k8s/test_k8s_configmap.py` loads `configmap.yaml` and `configmap-sandbox.yaml`
- **THEN** these five tasks set `max_tokens: 64000`, and no other task sets `max_tokens`

### Requirement: DeepSeek tasks use the sampling of the publisher
Each task of `k8s/devops/configmap.yaml` and `k8s/devops/configmap-sandbox.yaml` that resolves to a DeepSeek model SHALL resolve to `temperature` 1.0 and `top_p` 1.0, also when it inherits `ai.model`. The tasks `alternatives` and `intake`, which run on the local model, SHALL keep `temperature` 0.1 and `top_p` 0.95.

#### Scenario: A task that inherits the model
- **WHEN** `tests/k8s/test_k8s_configmap.py` resolves each task of the two ConfigMaps with `AIConfig.for_task`
- **THEN** each task on DeepSeek, `review` and `review_defects` included, has `temperature` 1.0 and `top_p` 1.0

#### Scenario: The tasks on the local model
- **WHEN** the same test resolves `alternatives` and `intake`
- **THEN** each has `temperature` 0.1 and `top_p` 0.95
